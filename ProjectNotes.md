
 # production link (CloudFront, HTTPS) - API caching disabled, working
    https://d2h2xplm1feih8.cloudfront.net

 # direct Elastic Beanstalk link (origin / fallback)
    http://cloudmart-env.eba-wbku2kbr.us-east-1.elasticbeanstalk.com/index.html

# To SQL query:

    eb ssh cloudmart-env or eb ssh cloudmart-env --region us-east-1

    psql -h ecamp-db.c47c866kgmgc.us-east-1.rds.amazonaws.com -U ebuser -d campus_marketplace 

 # to deploy to the existing environment (cloudmart-env):
 eb deploy cloudmart-env --region us-east-1

# Updating the production link (CloudFront)
 Production URL:        https://d2h2xplm1feih8.cloudfront.net
 CloudFront dist ID:    ET105IORISFM3
 EB environment:        cloudmart-env
 EB origin (CNAME):     cloudmart-env.eba-wbku2kbr.us-east-1.elasticbeanstalk.com

# HOW IT WORKS: CloudFront sits in front of the EB environment. Deploying with
 `eb deploy` ships new code to EB, but CloudFront keeps serving cached copies until they expire. After every deploy, deploy + invalidate the cache.

# 1) Deploy the latest code to Elastic Beanstalk
   cd Cloudmart
   eb deploy cloudmart-env --region us-east-1
   eb status cloudmart-env --region us-east-1      # confirm Status: Ready, Health: Green

# 2) Find the CloudFront distribution for the production domain
   aws cloudfront list-distributions \
   --query "DistributionList.Items[?DomainName=='d2h2xplm1feih8.cloudfront.net'].[Id,DomainName,Status,Enabled,Origins.Items[].DomainName]" \
   --output json

# 3) (Optional) Inspect the full distribution config before changing anything
aws cloudfront get-distribution-config --id ET105IORISFM3 --output json > /tmp/cf_cfg.json

# 4) Check whether CloudFront is caching the API (second call should NOT be a hit)
curl -s -D - -o /dev/null "https://d2h2xplm1feih8.cloudfront.net/api/listings"
#   Look for: x-cache: Miss/Hit and age. "Hit" on a repeat = API is being cached (bad).

# 5) Purge the CloudFront cache after a deploy
aws cloudfront create-invalidation --distribution-id ET105IORISFM3 --paths "/*"
#   Or target only what changed (faster):
aws cloudfront create-invalidation --distribution-id ET105IORISFM3 --paths "/api/*" "/" "/index.html"

# 6) Check invalidation status until "Completed"
aws cloudfront get-invalidation --distribution-id ET105IORISFM3 --id <INVALIDATION_ID> \
  --query "Invalidation.Status" --output text

# 7) Verify the production link end-to-end
curl -s https://d2h2xplm1feih8.cloudfront.net/api/health
#   expect: {"database":"connected","status":"healthy"}
curl -s -o /dev/null -w "%{http_code}\n" https://d2h2xplm1feih8.cloudfront.net/
curl -s -o /dev/null -w "%{http_code}\n" https://d2h2xplm1feih8.cloudfront.net/index.html

# NOTE ON API CACHING:
#   The distribution has no /api/* cache behavior and a default TTL of 1 day,
#   so it used to cache GET /api/* responses (stale listings/wallet/messages).
#   This is fixed at the origin in application.py with an after_request hook
#   that sends "Cache-Control: no-store" on /api/* (image routes excluded).
#   No CloudFront config change is required for that fix.

# NOTE ON UpdatingDistribution:
#   `aws cloudfront update-distribution ...` currently fails with:
#     InvalidArgument: Distributions with the None pricing plan can't have the
#     following features: pricingplanDistributionLimitZero
#   That is an account-level CloudFront pricing-plan restriction, not a config
#   error. To add a native /api/* behavior (CachingDisabled + AllViewer), edit
#   the distribution in the AWS Console; it may ask you to move the distribution
#   to pay-as-you-go / a pricing plan first.


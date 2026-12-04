from better_profanity import profanity

profanity.load_censor_words()

def contains_profanity(*texts):
    for text in texts:
        if not text:
            continue
        # Also check each word without numbers or underscores on its ends, so "damn99" is caught.
        trimmed = " ".join(word.strip("0123456789_") for word in text.split())
        if profanity.contains_profanity(text) or profanity.contains_profanity(trimmed):
            return True
    return False

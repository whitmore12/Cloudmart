from better_profanity import profanity

profanity.load_censor_words()

def contains_profanity(*texts):
    for text in texts:
        if not text:
            continue
        trimmed = " ".join(word.strip("0123456789_") for word in text.split())
        if profanity.contains_profanity(text) or profanity.contains_profanity(trimmed):
            return True
    return False

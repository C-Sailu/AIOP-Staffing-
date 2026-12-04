def handle_error(error):

    error_message = str(error)
    message_lower = error_message.lower()

    if any(word in message_lower for word in [
    "api key",
    "gemini_api_key",
    "unauthorized",
    "authentication",
    "401",
    "permission denied"
]):
        error_type = "API_AUTHENTICATION_ERROR"
        

    elif any(word in message_lower for word in [
        "quota", "rate limit", "429", "resource_exhausted"
    ]):
        error_type = "API_QUOTA_ERROR"

    elif any(word in message_lower for word in [
        "timeout", "timed out"
    ]):
        error_type = "API_TIMEOUT_ERROR"

    elif any(word in message_lower for word in [
        "json", "decode"
    ]):
        error_type = "JSON_PARSING_ERROR"

    elif any(word in message_lower for word in [
        "validation", "invalid skill",
        "missing field"
    ]):
        error_type = "VALIDATION_ERROR"

    elif "prompt cannot be empty" in message_lower:
        error_type = "INVALID_INPUT_ERROR"

    else:
        error_type = "LLM_PROCESSING_ERROR"

    return {
        "success": False,
        "error_type": error_type,
        "message": error_message
    }

def no_store(get_response):
    """Nothing HomeTeX serves should be cached: the API holds private documents."""

    def middleware(request):
        response = get_response(request)
        response["Cache-Control"] = "no-store"
        return response

    return middleware

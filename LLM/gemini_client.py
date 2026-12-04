
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load environment variables
BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

load_dotenv(os.path.join(BASE_DIR, ".env"))

# Gemini configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-3.1-flash-lite"


def get_gemini_client():

    try:
        if not GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY is missing in .env file"
            )

        return genai.Client(api_key=GEMINI_API_KEY)

    except Exception as error:
        raise RuntimeError(
            f"Gemini client initialization failed: {str(error)}"
        )
# Asynchronous Gemini function
async def generate_response_async(
    prompt,
    temperature=0.2,
    response_schema=None
):

    try:
        if not GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY is missing in .env file"
            )

        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        config = types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json" if response_schema else None,
            response_schema=response_schema
        )

        # Create an asynchronous Gemini client
        async with genai.Client(api_key=GEMINI_API_KEY).aio as client:

            # Send a non-blocking Gemini request
            response = await client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=config
            )

        if not response.text:
            raise ValueError("Gemini returned an empty response")

        return response.text

    except Exception as error:
        raise RuntimeError(
            f"Async Gemini response generation failed: {str(error)}"
        )

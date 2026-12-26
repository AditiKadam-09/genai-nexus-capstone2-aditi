"""The only file that knows about Gemini."""
import json
import os
import re
import time

from google import genai
from google.genai import errors, types

DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiLLM:
    def __init__(self):
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set. Copy .env.example to .env and add your key.")
        self.client = genai.Client(api_key=key)
        self.model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)

    def user_message(self, text: str):
        return types.Content(role="user", parts=[types.Part(text=text)])

    def tool_results(self, results: list[tuple[dict, str]]):
        parts = [types.Part(function_response=types.FunctionResponse(
            id=call["id"], name=call["name"], response={"result": text})) for call, text in results]
        return types.Content(role="user", parts=parts)

    def generate(self, system: str, history: list, tools: list[dict]):
        """Returns (content to keep in history, text, tool calls)."""
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t["name"], description=t["description"],
                                          parameters_json_schema=t["schema"]) for t in tools])])
        response = self._with_retry(history, config)
        content = response.candidates[0].content if response.candidates else None
        parts = (content.parts or []) if content else []
        text = "".join(p.text for p in parts if p.text and not p.thought)
        calls = [{"id": p.function_call.id, "name": p.function_call.name, "args": dict(p.function_call.args or {})}
                 for p in parts if p.function_call]
        return content, text, calls

    def _with_retry(self, history, config):
        """The free tier limits requests per minute: wait and try again."""
        for attempt in range(6):
            try:
                return self.client.models.generate_content(model=self.model, contents=history, config=config)
            except errors.APIError as exc:
                if exc.code not in (429, 500, 503, 504) or attempt == 5:
                    raise
                asked = re.search(r"retry(?:Delay)?['\"]?\s*(?:in|:)\s*['\"]?([\d.]+)s", json.dumps(str(exc)), re.I)
                time.sleep(min(float(asked.group(1)) + 1 if asked else 5 * 2 ** attempt, 65))
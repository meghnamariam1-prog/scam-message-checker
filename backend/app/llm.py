"""Amazon Bedrock client (Converse API with tool use).

Credentials come from the EC2 instance's IAM role, so there is no LLM API key
anywhere in the code, the repo or the front end.
"""


class BedrockLLM:
    def __init__(self, model_id: str, region: str, max_tokens: int = 800):
        import boto3
        from botocore.config import Config

        self.model_id = model_id
        self.max_tokens = max_tokens
        self.client = boto3.client(
            "bedrock-runtime", region_name=region,
            config=Config(connect_timeout=5, read_timeout=30,
                          retries={"max_attempts": 3, "mode": "standard"}))

    def converse(self, system: str, messages: list, tools: list) -> dict:
        kwargs = dict(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=messages,
            inferenceConfig={"maxTokens": self.max_tokens, "temperature": 0.2},
        )
        if tools:  # Bedrock rejects an empty tool list
            kwargs["toolConfig"] = {"tools": tools}
        return self.client.converse(**kwargs)

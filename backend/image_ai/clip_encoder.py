from .settings import MODEL_NAME, MODEL_REVISION, TAG_PROMPTS
from .vectors import normalize_vectors


class CLIPEncoder:
    def __init__(self, device="cpu"):
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.torch = torch
        self.device = torch.device(device)
        self.processor = CLIPProcessor.from_pretrained(MODEL_NAME, revision=MODEL_REVISION)
        self.model = CLIPModel.from_pretrained(
            MODEL_NAME, revision=MODEL_REVISION, use_safetensors=True
        ).to(self.device).eval()
        self.tag_vectors = self._encode_text([prompt for _, prompt in TAG_PROMPTS])

    def _encode_text(self, prompts):
        inputs = self.processor(text=prompts, padding=True, return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            vectors = self.model.get_text_features(**inputs)
        return normalize_vectors(vectors.float().cpu().numpy())

    def encode_image(self, image):
        inputs = self.processor(images=image, return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            vector = self.model.get_image_features(**inputs)[0]
        return normalize_vectors(vector.float().cpu().numpy())

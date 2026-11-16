import torch
import onnxruntime as ort
from PIL import Image
from transformers import CLIPProcessor, CLIPModel

MODEL_ID = "openai/clip-vit-base-patch32"
OUTPUT_ONNX = "clip_vision_optimized.onnx"


class CLIPVisionWrapper(torch.nn.Module):
    def __init__(self, clip_model: CLIPModel):
        super().__init__()
        self.vision_model = clip_model.vision_model
        self.visual_projection = clip_model.visual_projection

    def forward(self, pixel_values: torch.Tensor) -> torch.Tensor:
        vision_outputs = self.vision_model(pixel_values=pixel_values)
        pooled_output = vision_outputs.pooler_output        # (batch, 768)
        image_embeds = self.visual_projection(pooled_output)  # (batch, 512)
        return image_embeds / image_embeds.norm(p=2, dim=-1, keepdim=True)


def export_vision():
    print(f"Loading {MODEL_ID} on CPU for ONNX export...")
    processor = CLIPProcessor.from_pretrained(MODEL_ID)
    model = CLIPModel.from_pretrained(MODEL_ID).eval()
    wrapper = CLIPVisionWrapper(model).eval()

    dummy_img = Image.new("RGB", (224, 224), color=(128, 128, 128))
    inputs = processor(images=dummy_img, return_tensors="pt")

    print(f"Exporting to {OUTPUT_ONNX}...")
    torch.onnx.export(
        wrapper,
        (inputs["pixel_values"],),
        OUTPUT_ONNX,
        input_names=["pixel_values"],
        output_names=["image_embeds"],
        dynamic_axes={"pixel_values": {0: "batch_size"}, "image_embeds": {0: "batch_size"}},
        opset_version=18,
        dynamo=False,
    )

    # Verify ONNX Runtime CPU inference
    session = ort.InferenceSession(OUTPUT_ONNX, providers=["CPUExecutionProvider"])
    np_inputs = processor(images=dummy_img, return_tensors="np")
    out = session.run(None, {"pixel_values": np_inputs["pixel_values"]})[0]
    assert out.shape == (1, 512), f"Unexpected shape: {out.shape}"
    print(f"✅ Exported & verified {OUTPUT_ONNX} -> shape {out.shape} (0 VRAM)")


if __name__ == "__main__":
    export_vision()
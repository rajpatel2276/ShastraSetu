import torch
import onnxruntime as ort
from transformers import CLIPProcessor, CLIPModel

model_id = "openai/clip-vit-base-patch32"
base_model = CLIPModel.from_pretrained(model_id)
processor = CLIPProcessor.from_pretrained(model_id)

class TextEncoderWrapper(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask):
        outputs = self.model.get_text_features(input_ids=input_ids, attention_mask=attention_mask)
        if isinstance(outputs, torch.Tensor):
            return outputs
        if hasattr(outputs, "text_embeds") and outputs.text_embeds is not None:
            return outputs.text_embeds
        if hasattr(outputs, "pooler_output") and outputs.pooler_output is not None:
            return outputs.pooler_output
        return outputs[0]

wrapped_model = TextEncoderWrapper(base_model).eval()
inputs = processor(text=["Compare LoRA and QLoRA memory overhead"], return_tensors="pt", padding=True, truncation=True)

torch.onnx.export(
    wrapped_model,
    (inputs["input_ids"], inputs["attention_mask"]),
    "clip_text_optimized.onnx",
    export_params=True,
    opset_version=18,
    do_constant_folding=True,
    input_names=["input_ids", "attention_mask"],
    output_names=["text_embeds"],
    dynamic_axes={
        "input_ids": {0: "batch_size", 1: "sequence_length"},
        "attention_mask": {0: "batch_size", 1: "sequence_length"},
        "text_embeds": {0: "batch_size"}
    }
)

# Verify parity
with torch.no_grad():
    pt_vec = wrapped_model(inputs["input_ids"], inputs["attention_mask"]).numpy().flatten()

np_inputs = processor(text=["Compare LoRA and QLoRA memory overhead"], return_tensors="np", padding=True, truncation=True)
session = ort.InferenceSession("clip_text_optimized.onnx", providers=["CPUExecutionProvider"])
onnx_vec = session.run(None, {
    "input_ids": np_inputs["input_ids"],
    "attention_mask": np_inputs["attention_mask"]
})[0].flatten()

diff = abs(pt_vec - onnx_vec).max()
print(f"✅ Export complete. Max vector difference: {diff:.8f}")
assert diff < 1e-4, "Vector parity check failed!"
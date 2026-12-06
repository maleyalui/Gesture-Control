from hand_tracker import ensure_model

model = ensure_model()

print("Model path:", model.resolve())
print("Model exists:", model.exists())
print("Model size:", model.stat().st_size)
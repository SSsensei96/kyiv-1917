import os
from newspaper_ocr import Pipeline
from newspaper_ocr.recognizers.tesseract import TesseractRecognizer

# Paths
model_dir = r'./data\models'
tessdata_dir = r'./data\models'

# Create the recognizer with explicit tessdata_dir
recognizer = TesseractRecognizer(
    model="orus",
    tessdata_dir=tessdata_dir
)

# Create the pipeline using the custom recognizer
pipe = Pipeline(
    recognizer=recognizer,
    model_cache_dir=model_dir
)

# Process the image – result is a plain string
result = pipe.ocr("OCR_Processing/input_test/line_crop.png")

print("===== PIPELINE OUTPUT =====")
print(result)                    # <-- remove ["text"]

with open("output_test.md", "w", encoding="utf-8") as f:
    f.write(result)              # <-- remove ["text"]

print("\nSaved to output_test.md")
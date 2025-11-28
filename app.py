"""
Gradio demo for Palm Line Segmentation and Analysis
"""

import gradio as gr
import cv2
import numpy as np
import torch
from PIL import Image
import os

# Try importing the model and utilities
try:
    import segmentation_models_pytorch as smp
    from utils.feature_extraction import extract_palm_features, classify_palm
    import albumentations as A
    from albumentations.pytorch import ToTensorV2
    SMP_AVAILABLE = True
except ImportError:
    SMP_AVAILABLE = False
    print("Warning: Some dependencies not available. Running in demo mode.")


MODEL_PATH = "results/best_model.pth"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# Load model
model = None
if SMP_AVAILABLE and os.path.exists(MODEL_PATH):
    try:
        model = smp.Unet(
            encoder_name="resnet18",
            encoder_weights=None,
            in_channels=3,
            classes=4,
        )
        model.load_state_dict(torch.load(MODEL_PATH, map_location=DEVICE))
        model.to(DEVICE)
        model.eval()
        print("Model loaded successfully!")
    except Exception as e:
        print(f"Could not load model: {e}")


def get_preprocessing():
    """Get preprocessing for the model"""
    return A.Compose([
        A.Resize(256, 256),
        A.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
        ToTensorV2(),
    ])


def create_overlay(image, mask):
    """Create a visualization overlay of the segmentation on the original image"""
    # Convert image to numpy if needed
    if isinstance(image, Image.Image):
        image = np.array(image)
    
    # Resize mask to match image if needed
    if mask.shape[:2] != image.shape[:2]:
        mask = cv2.resize(mask, (image.shape[1], image.shape[0]), interpolation=cv2.INTER_NEAREST)
    
    # Create colored overlay
    overlay = image.copy()
    
    # Color map: 1=Life (Red), 2=Head (Green), 3=Heart (Blue)
    colors = {
        1: (255, 0, 0),      # Life - Red
        2: (0, 255, 0),      # Head - Green  
        3: (0, 0, 255),      # Heart - Blue
    }
    
    for class_id, color in colors.items():
        class_mask = (mask == class_id)
        overlay[class_mask] = overlay[class_mask] * 0.5 + np.array(color) * 0.5
    
    return overlay.astype(np.uint8)


def process_palm_image(image):
    """
    Process a palm image through the pipeline.
    
    Args:
        image: PIL Image or numpy array
    
    Returns:
        overlay_image: Segmentation visualization
        features_text: Extracted features as text
        classification_text: Classification results
    """
    # Convert to numpy array
    if isinstance(image, Image.Image):
        image_np = np.array(image)
    else:
        image_np = image
    
    # If image is RGBA, convert to RGB
    if image_np.shape[-1] == 4:
        image_np = cv2.cvtColor(image_np, cv2.COLOR_RGBA2RGB)
    
    # Check if model exists
    if model is None:
        # Demo mode - create a fake segmentation
        h, w = image_np.shape[:2]
        mask = np.zeros((h, w), dtype=np.uint8)
        
        # Draw some fake lines for demo
        cv2.line(mask, (w//4, h//2), (w//4, 3*h//4), 1, 3)  # Life
        cv2.line(mask, (w//4, h//2), (3*w//4, h//2), 2, 3)  # Head
        cv2.line(mask, (w//4, h//3), (3*w//4, h//4), 3, 3)  # Heart
        
        features_text = "**Demo Mode** - No trained model available\n\n"
        features_text += "Install dependencies and train a model to see real results."
        classification_text = "Demo Mode"
        
    else:
        # Real inference
        preprocessing = get_preprocessing()
        preprocessed = preprocessing(image=image_np)
        image_tensor = preprocessed['image'].unsqueeze(0).to(DEVICE)
        
        with torch.no_grad():
            output = model(image_tensor)
            pred_mask = output.argmax(dim=1).squeeze(0).cpu().numpy()
        
        # Resize prediction back to original size
        mask = cv2.resize(pred_mask.astype(np.uint8), (image_np.shape[1], image_np.shape[0]), 
                         interpolation=cv2.INTER_NEAREST)
        
        # Extract features
        features = extract_palm_features(mask)
        
        # Format features text
        features_text = "## Extracted Features\n\n"
        features_text += "### Line Lengths (pixels)\n"
        features_text += f"- **Life Line**: {features['life_length']:.1f}\n"
        features_text += f"- **Head Line**: {features['head_length']:.1f}\n"
        features_text += f"- **Heart Line**: {features['heart_length']:.1f}\n\n"
        
        features_text += "### Curvature (Tortuosity)\n"
        features_text += f"- **Life Line**: {features['life_curvature']:.2f}\n"
        features_text += f"- **Head Line**: {features['head_curvature']:.2f}\n"
        features_text += f"- **Heart Line**: {features['heart_curvature']:.2f}\n\n"
        
        features_text += "### Line Angles (degrees)\n"
        features_text += f"- **Life Line**: {features['life_angle']:.1f}°\n"
        features_text += f"- **Head Line**: {features['head_angle']:.1f}°\n"
        features_text += f"- **Heart Line**: {features['heart_angle']:.1f}°\n\n"
        
        features_text += "### Intersections\n"
        features_text += f"- **Life-Head**: {features['life_head_intersection']}\n"
        features_text += f"- **Life-Heart**: {features['life_heart_intersection']}\n"
        features_text += f"- **Head-Heart**: {features['head_heart_intersection']}\n"
        
        # Classify
        classification = classify_palm(features)
        
        classification_text = "## Palm Analysis\n\n"
        classification_text += f"### Dominant Line\n"
        classification_text += f"**{classification['dominant_line']}** (Confidence: {classification['confidence']:.1%})\n\n"
        classification_text += f"### Palm Type\n"
        classification_text += f"**{classification['palm_type']}**\n\n"
        classification_text += f"### Career Shift Indicator\n"
        classification_text += f"**{classification['career_shift_indicator']}** "
        classification_text += f"(Confidence: {classification['career_shift_confidence']:.1%})\n"
    
    # Create overlay
    overlay_img = create_overlay(image_np, mask)
    
    return overlay_img, features_text, classification_text


# Create Gradio interface
with gr.Blocks(title="Palm Line Segmentation & Analysis") as demo:
    gr.Markdown("# 🖐️ Palm Line Segmentation & Analysis")
    gr.Markdown("""
    Upload a palm image to segment major palm lines (Life, Head, Heart) and extract interpretable features.
    
    - **Red**: Life Line
    - **Green**: Head Line  
    - **Blue**: Heart Line
    """)
    
    with gr.Row():
        with gr.Column():
            input_image = gr.Image(label="Upload Palm Image", type="pil")
            analyze_btn = gr.Button("Analyze Palm", variant="primary")
        
        with gr.Column():
            output_image = gr.Image(label="Segmentation Result")
    
    with gr.Row():
        with gr.Column():
            features_output = gr.Markdown(label="Extracted Features")
        
        with gr.Column():
            classification_output = gr.Markdown(label="Palm Classification")
    
    analyze_btn.click(
        fn=process_palm_image,
        inputs=[input_image],
        outputs=[output_image, features_output, classification_output]
    )
    
    gr.Markdown("""
    ---
    ### About
    This system uses a U-Net model to segment palm lines and extracts geometric features for interpretation.
    Features are data-driven and computed from the segmentation masks, not hard-coded.
    
    **Note**: For best results, ensure the palm is clearly visible with good lighting.
    """)


if __name__ == "__main__":
    demo.launch(share=False)

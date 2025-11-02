"""
SageMaker inference handler.
This script serves as the entry point for SageMaker inference.
"""

import json
import logging
import os
import sys
from typing import Dict, List
import traceback

from model_handler import ModelHandler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Global model handler
model_handler = None


def model_fn(model_dir: str):
    """
    Load the model for inference.
    This function is called by SageMaker when the container starts.

    Args:
        model_dir: Directory where model artifacts are stored

    Returns:
        Loaded model handler
    """
    global model_handler

    try:
        logger.info(f"Loading model from {model_dir}")
        config_path = os.path.join(model_dir, "config.yaml")

        model_handler = ModelHandler(config_path)
        load_time = model_handler.load_model()

        logger.info(f"Model loaded successfully in {load_time:.2f}s")
        return model_handler

    except Exception as e:
        logger.error(f"Error loading model: {str(e)}")
        logger.error(traceback.format_exc())
        raise


def input_fn(request_body: str, content_type: str = 'application/json'):
    """
    Parse input data payload.

    Args:
        request_body: The request body
        content_type: The content type of the request

    Returns:
        Parsed input data
    """
    logger.info(f"Received request with content_type: {content_type}")

    if content_type == 'application/json':
        data = json.loads(request_body)

        # Support both single and batch inputs
        if isinstance(data, dict):
            if 'inputs' in data:
                inputs = data['inputs']
                params = data.get('parameters', {})
            elif 'text' in data:
                inputs = [data['text']]
                params = data.get('parameters', {})
            else:
                raise ValueError("Request must contain 'inputs' or 'text' field")
        elif isinstance(data, list):
            inputs = data
            params = {}
        elif isinstance(data, str):
            inputs = [data]
            params = {}
        else:
            raise ValueError(f"Unsupported input format: {type(data)}")

        # Ensure inputs is a list
        if not isinstance(inputs, list):
            inputs = [inputs]

        return {"inputs": inputs, "parameters": params}

    elif content_type == 'text/plain':
        return {"inputs": [request_body], "parameters": {}}

    else:
        raise ValueError(f"Unsupported content type: {content_type}")


def predict_fn(data: Dict, model):
    """
    Apply model to input data.

    Args:
        data: Parsed input data
        model: Loaded model handler

    Returns:
        Prediction results
    """
    try:
        inputs = data['inputs']
        params = data.get('parameters', {})

        logger.info(f"Running prediction on {len(inputs)} inputs")
        predictions, inference_time = model.predict(inputs, params)

        return {
            "predictions": predictions,
            "metadata": {
                "inference_time_seconds": inference_time,
                "model_info": model.get_model_info()
            }
        }

    except Exception as e:
        logger.error(f"Error during prediction: {str(e)}")
        logger.error(traceback.format_exc())
        raise


def output_fn(prediction: Dict, accept: str = 'application/json'):
    """
    Format prediction output.

    Args:
        prediction: The prediction result
        accept: The accept header of the request

    Returns:
        Formatted output
    """
    if accept == 'application/json':
        return json.dumps(prediction), 'application/json'

    elif accept == 'text/plain':
        # Return just the predictions as text
        predictions = prediction.get('predictions', [])
        return '\n'.join(predictions), 'text/plain'

    else:
        raise ValueError(f"Unsupported accept type: {accept}")


# Health check endpoint
def ping():
    """
    Health check endpoint.

    Returns:
        200 if the model is loaded and ready
    """
    if model_handler is not None:
        logger.info("Health check: OK")
        return 200, "Healthy"
    else:
        logger.error("Health check: Model not loaded")
        return 503, "Model not loaded"


if __name__ == "__main__":
    # For local testing
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "test":
        print("Testing inference handler...")

        # Mock model directory
        model_dir = "/opt/ml/model"
        os.makedirs(model_dir, exist_ok=True)

        # Load model
        handler = model_fn(model_dir)

        # Test input
        test_input = json.dumps({
            "inputs": ["Translate to German: Hello, how are you?"],
            "parameters": {"max_length": 128}
        })

        # Process request
        parsed_input = input_fn(test_input, 'application/json')
        result = predict_fn(parsed_input, handler)
        output, content_type = output_fn(result, 'application/json')

        print(f"\nResult:\n{output}")

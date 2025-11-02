"""
Script to test the model handler locally before deploying to SageMaker.
"""

import sys
import os
import logging

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from model_handler import ModelHandler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_model_loading():
    """Test model loading."""
    logger.info("\n=== Testing Model Loading ===")

    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'config.yaml')
    handler = ModelHandler(config_path)

    # Load model
    load_time = handler.load_model()
    logger.info(f"Model loaded in {load_time:.2f}s")

    # Get model info
    info = handler.get_model_info()
    logger.info("\nModel Information:")
    for key, value in info.items():
        logger.info(f"  {key}: {value}")

    return handler


def test_inference(handler: ModelHandler):
    """Test inference."""
    logger.info("\n=== Testing Inference ===")

    test_inputs = [
        "Translate to French: Hello, how are you?",
        "Summarize: The quick brown fox jumps over the lazy dog.",
        "Answer the question: What is machine learning?"
    ]

    for i, text in enumerate(test_inputs, 1):
        logger.info(f"\n--- Test {i} ---")
        logger.info(f"Input: {text}")

        predictions, inference_time = handler.predict([text])

        logger.info(f"Output: {predictions[0]}")
        logger.info(f"Inference time: {inference_time:.3f}s")


def test_batch_inference(handler: ModelHandler):
    """Test batch inference."""
    logger.info("\n=== Testing Batch Inference ===")

    batch_inputs = [
        "Translate to German: Good morning!",
        "Translate to Spanish: Thank you.",
        "Translate to Japanese: Welcome!"
    ]

    logger.info(f"Batch size: {len(batch_inputs)}")

    predictions, inference_time = handler.predict(batch_inputs)

    for i, (inp, out) in enumerate(zip(batch_inputs, predictions), 1):
        logger.info(f"\nInput {i}: {inp}")
        logger.info(f"Output {i}: {out}")

    logger.info(f"\nTotal inference time: {inference_time:.3f}s")
    logger.info(f"Average per input: {inference_time/len(batch_inputs):.3f}s")


def test_custom_parameters(handler: ModelHandler):
    """Test with custom parameters."""
    logger.info("\n=== Testing Custom Parameters ===")

    text = "Translate to French: The weather is beautiful today."

    # Test with different parameters
    params_list = [
        {"max_length": 64, "temperature": 0.5, "num_beams": 2},
        {"max_length": 128, "temperature": 0.9, "num_beams": 6}
    ]

    for i, params in enumerate(params_list, 1):
        logger.info(f"\n--- Parameters Set {i} ---")
        logger.info(f"Parameters: {params}")

        predictions, inference_time = handler.predict([text], params)

        logger.info(f"Output: {predictions[0]}")
        logger.info(f"Inference time: {inference_time:.3f}s")


def main():
    """Main test function."""
    logger.info("Starting local model tests...")

    try:
        # Load model
        handler = test_model_loading()

        # Run tests
        test_inference(handler)
        test_batch_inference(handler)
        test_custom_parameters(handler)

        logger.info("\n=== All local tests passed! ===")
        logger.info("Model is ready for deployment to SageMaker")

    except Exception as e:
        logger.error(f"Test failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()

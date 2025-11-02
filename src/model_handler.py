"""
Model handler for FLAN-T5 with quantization support.
Handles model loading, inference, and optimization.
"""

import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM, BitsAndBytesConfig
import logging
import time
from typing import Dict, List, Optional
import yaml
import os

logger = logging.getLogger(__name__)


class ModelHandler:
    """Handles model loading and inference with optional quantization."""

    def __init__(self, config_path: str = "/opt/ml/model/config.yaml"):
        """
        Initialize the model handler.

        Args:
            config_path: Path to configuration file
        """
        self.config = self._load_config(config_path)
        self.model = None
        self.tokenizer = None
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Using device: {self.device}")

    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file."""
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                return yaml.safe_load(f)
        else:
            # Default config if file doesn't exist
            logger.warning(f"Config file not found at {config_path}, using defaults")
            return {
                'model': {
                    'name': 'google/flan-t5-small',
                    'quantization': {'enabled': False}
                },
                'inference': {
                    'max_length': 512,
                    'temperature': 0.7,
                    'top_p': 0.9,
                    'num_beams': 4
                }
            }

    def load_model(self):
        """Load the model and tokenizer with optional quantization."""
        start_time = time.time()
        model_name = self.config['model']['name']
        quant_config = self.config['model'].get('quantization', {})

        logger.info(f"Loading model: {model_name}")

        # Load tokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)

        # Configure quantization if enabled
        if quant_config.get('enabled', False) and torch.cuda.is_available():
            logger.info("Loading model with 8-bit quantization")
            bnb_config = BitsAndBytesConfig(
                load_in_8bit=True,
                bnb_8bit_compute_dtype=torch.float16,
                bnb_8bit_use_double_quant=True,
                bnb_8bit_quant_type="nf4"
            )

            self.model = AutoModelForSeq2SeqLM.from_pretrained(
                model_name,
                quantization_config=bnb_config,
                device_map="auto",
                torch_dtype=torch.float16
            )
        else:
            logger.info("Loading model without quantization")
            self.model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
            self.model.to(self.device)

        # Set model to evaluation mode
        self.model.eval()

        load_time = time.time() - start_time
        logger.info(f"Model loaded successfully in {load_time:.2f} seconds")

        # Log model memory footprint
        if torch.cuda.is_available():
            memory_allocated = torch.cuda.memory_allocated() / 1024**3
            logger.info(f"GPU memory allocated: {memory_allocated:.2f} GB")

        return load_time

    def predict(self, inputs: List[str], params: Optional[Dict] = None) -> List[str]:
        """
        Run inference on input texts.

        Args:
            inputs: List of input texts
            params: Optional inference parameters

        Returns:
            List of generated texts
        """
        if self.model is None or self.tokenizer is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        # Get inference parameters
        inference_config = self.config.get('inference', {})
        max_length = params.get('max_length', inference_config.get('max_length', 512)) if params else inference_config.get('max_length', 512)
        temperature = params.get('temperature', inference_config.get('temperature', 0.7)) if params else inference_config.get('temperature', 0.7)
        top_p = params.get('top_p', inference_config.get('top_p', 0.9)) if params else inference_config.get('top_p', 0.9)
        num_beams = params.get('num_beams', inference_config.get('num_beams', 4)) if params else inference_config.get('num_beams', 4)

        logger.info(f"Running inference on {len(inputs)} inputs")

        # Tokenize inputs
        start_time = time.time()
        encoded = self.tokenizer(
            inputs,
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="pt"
        ).to(self.device)

        # Generate outputs
        with torch.no_grad():
            outputs = self.model.generate(
                **encoded,
                max_length=max_length,
                temperature=temperature,
                top_p=top_p,
                num_beams=num_beams,
                early_stopping=True
            )

        # Decode outputs
        decoded = self.tokenizer.batch_decode(outputs, skip_special_tokens=True)

        inference_time = time.time() - start_time
        logger.info(f"Inference completed in {inference_time:.2f} seconds")

        return decoded, inference_time

    def get_model_info(self) -> Dict:
        """Get model information and statistics."""
        info = {
            "model_name": self.config['model']['name'],
            "device": self.device,
            "quantization_enabled": self.config['model'].get('quantization', {}).get('enabled', False)
        }

        if torch.cuda.is_available():
            info.update({
                "gpu_name": torch.cuda.get_device_name(0),
                "gpu_memory_allocated_gb": torch.cuda.memory_allocated() / 1024**3,
                "gpu_memory_reserved_gb": torch.cuda.memory_reserved() / 1024**3
            })

        return info

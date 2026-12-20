import os

# Tes tidak boleh menyentuh database asli dan tidak butuh .env
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production")
os.environ.setdefault("AI_EVALUATOR_MODE", "normal")
os.environ.setdefault("WS_SERVER_URL", "")
os.environ.setdefault("INTERNAL_API_KEY", "")
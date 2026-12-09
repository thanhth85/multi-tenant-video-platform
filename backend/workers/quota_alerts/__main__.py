from backend.shared.config import settings
from backend.workers.quota_alerts.worker import run

if __name__ == "__main__":
    settings.validate('quota-alerts')
    run()

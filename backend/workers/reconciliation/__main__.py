from backend.shared.config import settings
from backend.workers.reconciliation.worker import run

if __name__ == '__main__':
    settings.validate('reconciliation')
    run()

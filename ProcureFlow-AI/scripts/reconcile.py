import json
import sys
from pathlib import Path

from app.schemas.documents import Invoice, PurchaseOrder
from app.services.reconciliation import reconcile

inv = Invoice.model_validate_json(Path(sys.argv[1]).read_text())
po = PurchaseOrder.model_validate_json(Path(sys.argv[2]).read_text())
print(json.dumps(reconcile(inv, po), indent=2))

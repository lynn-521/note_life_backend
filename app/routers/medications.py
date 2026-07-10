from app.models import Medication
from app.routers.factory import make_crud_router
from app.schemas import MedicationSchema

router = make_crud_router("/medications", "medications", Medication, MedicationSchema, "med_")

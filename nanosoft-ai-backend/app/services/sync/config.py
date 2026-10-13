import logging
from app.config import settings

log = logging.getLogger("sync_engine")

ENDPOINTS = [
    "/getAssets", "/getPPM", "/getBDM", "/getFA", "/getSB", "/getContract", "/getEmployee",
    "/getLocation", "/getBuilding", "/getFloor", "/getSpot", "/getHierarchy",
    "/EmpDeployment",            # no "get"
    "/getAssetSubComponent",     # keeps "get"
    "/AssetWarranty",            # no "get"
    "/AssetSpareParts",          # no "get"
    "/AssetFrequency",           # no "get"
]
LOGIN_USERNAME = settings.LOGIN_USERNAME
LOGIN_PASSWORD = settings.LOGIN_PASSWORD
REQUEST_TIMEOUT = 120
MAX_RETRIES = 3
PAGE_SIZE = settings.SYNC_PAGE_SIZE
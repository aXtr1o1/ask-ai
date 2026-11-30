# Dynamic module fields — wraps catalog.py so the prompt builder has the same interface as the static version
from app.api.advance_dynamic.catalog import get_client_module_fields_map


def get_module_fields(client_name: str) -> dict[str, list[str]]:
    """
    Return { service_key: [field_names] } live from DB for the given client.
    Drop-in replacement for the static MODULE_FIELDS dict.
    """
    return get_client_module_fields_map(client_name)


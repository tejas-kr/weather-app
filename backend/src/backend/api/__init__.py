"""HTTP API package. Import the factory from `backend.api.main`."""

__all__ = ["create_app"]


def __getattr__(name: str):
    # Lazy re-export avoids a package/main circular import.
    if name == "create_app":
        from .main import create_app

        return create_app
    raise AttributeError(name)

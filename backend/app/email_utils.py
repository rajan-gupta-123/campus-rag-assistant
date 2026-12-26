from pydantic import EmailStr, TypeAdapter

_email_adapter = TypeAdapter(EmailStr)


def normalize_email(value: str) -> str:
    return _email_adapter.validate_python(value.strip()).casefold()

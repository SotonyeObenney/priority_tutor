import string


def validate_password(
    password: str, confirm_password: str
) -> tuple[bool, str]:
  """Validates a user password and returns the result with a reason.

    Checks whether the provided password matches its confirmation, meets the
    minimum length requirement of 8 characters, and contains at least one
    standard ASCII punctuation character.

    Args:
        password (str): The primary password string to validate.
        confirm_password (str): The confirmation password string to compare
            against the primary password.

    Returns:
        tuple[bool, str]: A tuple containing:
            - bool: True if all validation rules pass, False otherwise.
            - str: A message explaining why validation succeeded or failed.

    Examples:
        >>> validate_password("Secret1!", "Secret1!")
        (True, 'Password is valid.')
        >>> validate_password("Secret1!", "Secret2!")
        (False, 'Passwords do not match.')
        >>> validate_password("Short!", "Short!")
        (False, 'Password must be at least 8 characters long.')
    """
  # 1. Check if both passwords match
  if password != confirm_password:
    return False, "Passwords do not match."

  # 2. Check if the password is at least 8 characters long
  if len(password) < 8:
    return False, "Password must be at least 8 characters long."

  # 3. Check if it contains at least one special character
  special_chars = set(string.punctuation)
  if not any(char in special_chars for char in password):
    return False, "Password must contain at least one special character."

  return True, "Password is valid."

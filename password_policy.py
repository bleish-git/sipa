"""Regola comune per la creazione e modifica delle password SIPA."""
PASSWORD_RULE = 'La password deve contenere almeno 8 caratteri, una lettera e un numero.'

def valid_password(password):
    return (isinstance(password,str) and len(password)>=8
            and any(c.isalpha() for c in password)
            and any(c.isdecimal() for c in password))

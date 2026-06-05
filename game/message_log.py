_messages = []
_MAX_MESSAGES = 30

def add(msg):
    _messages.append(msg)
    if len(_messages) > _MAX_MESSAGES:
        _messages.pop(0)

def get_latest():
    return _messages[-1] if _messages else ""

def get_all():
    return list(_messages)

def clear():
    _messages.clear()

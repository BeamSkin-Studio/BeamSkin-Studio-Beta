import importlib


class later:

    def __init__(self, name: str):
        self.__dict__["_name"] = name

    def __getattr__(self, attribute: str):
        return getattr(importlib.import_module(self._name), attribute)

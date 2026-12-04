
from pydantic import BaseModel


class ConfigurationCreate(BaseModel):

    configuration_name: str
    q: str
    location: str
    hl: str = "en"
    gl: str = "in"

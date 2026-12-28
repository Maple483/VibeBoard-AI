from pydantic import BaseModel, Field, field_validator

from .artwork.metadata import DISCOVERY_STYLES
from .seed import CATEGORIES


class InterestUpdate(BaseModel):
    categories: list[str] = Field(min_length=1, max_length=len(CATEGORIES))

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, categories):
        if any(category not in CATEGORIES for category in categories):
            raise ValueError("Choose from the available interests.")
        return list(dict.fromkeys(categories))


class StyleInterestUpdate(BaseModel):
    styles: list[str] = Field(min_length=1, max_length=len(DISCOVERY_STYLES))

    @field_validator("styles")
    @classmethod
    def validate_styles(cls, styles):
        if any(style not in DISCOVERY_STYLES for style in styles):
            raise ValueError("Choose from the available art styles.")
        return list(dict.fromkeys(styles))


class MoodboardCreate(BaseModel):
    name: str = Field(max_length=80)

    @field_validator("name")
    @classmethod
    def validate_name(cls, name):
        if not name.strip():
            raise ValueError("Enter a moodboard name.")
        return name.strip()

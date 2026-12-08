"""Schemas de cânone (`D-09`), cadeia episódica e ativos canônicos do benchmark (Doc 08 Seção 3)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.domain.governance import ConfigFingerprint

_CANON_REF_PATTERN = re.compile(r"^D-09#[a-z0-9_]+$")


def _validate_canon_ref(value: str) -> str:
    cleaned = value.strip()
    if not _CANON_REF_PATTERN.match(cleaned):
        raise ValueError(
            f"Referência canônica inválida: {value!r}. Formato esperado: 'D-09#<identificador>'."
        )
    return cleaned


class CharacterCanonEntry(BaseModel):
    """Personagem travado no cânone (`D-09`) — proibido usar foto de pessoa real."""

    model_config = ConfigDict(extra="forbid")

    canon_ref: str
    name: str = Field(min_length=1)
    visual_attributes_desc: str = Field(min_length=10)
    wardrobe_lock: str = Field(min_length=5)
    height_cm: float = Field(gt=0.0, le=300.0)
    voice_cast_id: str | None = None
    is_real_person_photo: Literal[False] = False

    @field_validator("canon_ref")
    @classmethod
    def _check_canon_ref(cls, value: str) -> str:
        return _validate_canon_ref(value)


class DUPLAHeightSheet(BaseModel):
    """`DUPLA_Height_Sheet` (`D-16`): proporção de altura travada entre os protagonistas."""

    model_config = ConfigDict(extra="forbid")

    asset_ref: str = Field(default="D-16#dupla_height_sheet", min_length=3)
    character_refs: list[str] = Field(min_length=2)
    height_ratios: dict[str, float]
    reference_image_uri: str = Field(min_length=3)
    is_real_person_photo: Literal[False] = False

    @field_validator("character_refs")
    @classmethod
    def _check_character_refs(cls, refs: list[str]) -> list[str]:
        return [_validate_canon_ref(ref) for ref in refs]

    @model_validator(mode="after")
    def _validate_ratios(self) -> DUPLAHeightSheet:
        if len(set(self.character_refs)) != len(self.character_refs):
            raise ValueError("DUPLAHeightSheet não pode repetir character_refs.")
        if set(self.height_ratios.keys()) != set(self.character_refs):
            raise ValueError("height_ratios deve cobrir exatamente os character_refs informados.")
        if any(ratio <= 0.0 for ratio in self.height_ratios.values()):
            raise ValueError("Todas as razões em height_ratios devem ser positivas (> 0).")
        return self


class SetPlate(BaseModel):
    """`Set_Plates` (`D-15`): imagem canônica vazia por ângulo de câmera + planta top-down."""

    model_config = ConfigDict(extra="forbid")

    canon_ref: str
    location_ref: str
    camera_angle: str = Field(min_length=3)
    lighting_profile: str = Field(min_length=3)
    empty_plate_uri: str = Field(min_length=3)
    top_down_map_uri: str = Field(min_length=3)
    is_real_person_photo: Literal[False] = False

    @field_validator("canon_ref", "location_ref")
    @classmethod
    def _check_refs(cls, value: str) -> str:
        return _validate_canon_ref(value)


class PropItem(BaseModel):
    """Utensílio/objeto travado dentro do `Prop_Kit` (`D-15`)."""

    model_config = ConfigDict(extra="forbid")

    canon_ref: str
    name: str = Field(min_length=2)
    description: str = Field(min_length=5)
    reference_uri: str = Field(min_length=3)

    @field_validator("canon_ref")
    @classmethod
    def _check_ref(cls, value: str) -> str:
        return _validate_canon_ref(value)


class PropKit(BaseModel):
    """`Prop_Kit` travado (`D-15`) reutilizado entre episódios para evitar deriva de objetos."""

    model_config = ConfigDict(extra="forbid")

    kit_id: str = Field(min_length=2)
    sheet_uri: str = Field(min_length=3)
    items: list[PropItem] = Field(min_length=1)
    is_real_person_photo: Literal[False] = False

    @model_validator(mode="after")
    def _validate_unique_props(self) -> PropKit:
        refs = [item.canon_ref for item in self.items]
        if len(refs) != len(set(refs)):
            raise ValueError("PropKit não pode conter canon_ref duplicados.")
        return self


class HeroDish(BaseModel):
    """`Hero_Dish` do episódio (`D-10`): imagem-âncora única do prato/objeto finalizado."""

    model_config = ConfigDict(extra="forbid")

    canon_ref: str
    episode_id: str = Field(min_length=2)
    dish_name: str = Field(min_length=2)
    anchor_image_uri: str = Field(min_length=3)
    visual_state_notes: str = Field(min_length=5)
    is_real_person_photo: Literal[False] = False

    @field_validator("canon_ref")
    @classmethod
    def _check_ref(cls, value: str) -> str:
        return _validate_canon_ref(value)


class HandsSheet(BaseModel):
    """`Hands_Sheet` (`D-16`): referência explícita de mãos, antebraço e punho por personagem."""

    model_config = ConfigDict(extra="forbid")

    canon_ref: str
    character_ref: str
    skin_and_sleeve_notes: str = Field(min_length=5)
    reference_image_uri: str = Field(min_length=3)
    is_real_person_photo: Literal[False] = False

    @field_validator("canon_ref", "character_ref")
    @classmethod
    def _check_refs(cls, value: str) -> str:
        return _validate_canon_ref(value)


class EpisodeChainEntry(BaseModel):
    """Entrada da cadeia serial `episode_chain[]` em `D-09` (Doc 08 Seção 2.3)."""

    model_config = ConfigDict(extra="forbid")

    ep_id: str = Field(min_length=2)
    micro_payoff_closed: str = Field(min_length=5)
    macro_cliffhanger_opened: str = Field(min_length=5)
    next_ep_hook_seed: str = Field(min_length=5)
    previous_ep_id: str | None = None


class CanonStateLedger(BaseModel):
    """`D-09` — Canon State Ledger imutável por Programa + cadeia episódica e ativos canônicos."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-09"] = "D-09"
    program_id: str = Field(min_length=2)
    source_work_ref: str = Field(default="D-00A", min_length=2)
    characters: list[CharacterCanonEntry] = Field(min_length=2)
    dupla_height_sheet: DUPLAHeightSheet
    set_plates: list[SetPlate] = Field(min_length=4)
    prop_kit: PropKit
    hero_dishes: list[HeroDish] = Field(default_factory=list)
    hands_sheets: list[HandsSheet] = Field(min_length=1)
    episode_chain: list[EpisodeChainEntry] = Field(default_factory=list)
    extra_canon_refs: dict[str, str] = Field(default_factory=dict)
    config_fingerprint: ConfigFingerprint | None = None

    @field_validator("extra_canon_refs")
    @classmethod
    def _check_extra_refs(cls, mapping: dict[str, str]) -> dict[str, str]:
        for key in mapping:
            _validate_canon_ref(key)
        return mapping

    @model_validator(mode="after")
    def _validate_internal_consistency(self) -> CanonStateLedger:
        char_refs = [c.canon_ref for c in self.characters]
        if len(char_refs) != len(set(char_refs)):
            raise ValueError("CanonStateLedger não pode conter personagens com canon_ref repetido.")
        char_ref_set = set(char_refs)

        missing_dupla = set(self.dupla_height_sheet.character_refs) - char_ref_set
        if missing_dupla:
            raise ValueError(
                f"DUPLAHeightSheet referencia personagens ausentes em D-09: {sorted(missing_dupla)}"
            )

        missing_hands = {h.character_ref for h in self.hands_sheets} - char_ref_set
        if missing_hands:
            raise ValueError(
                f"HandsSheet referencia personagens ausentes em D-09: {sorted(missing_hands)}"
            )

        ep_ids = [entry.ep_id for entry in self.episode_chain]
        if len(ep_ids) != len(set(ep_ids)):
            raise ValueError("episode_chain não pode conter ep_id duplicados.")

        return self

    def all_canon_refs(self) -> set[str]:
        """Retorna conjunto completo de referências `D-09#...` válidas neste ledger."""
        refs: set[str] = set()
        for char in self.characters:
            refs.add(char.canon_ref)
        for plate in self.set_plates:
            refs.add(plate.canon_ref)
            refs.add(plate.location_ref)
        for prop in self.prop_kit.items:
            refs.add(prop.canon_ref)
        for dish in self.hero_dishes:
            refs.add(dish.canon_ref)
        for hand in self.hands_sheets:
            refs.add(hand.canon_ref)
        refs.update(self.extra_canon_refs.keys())
        return refs

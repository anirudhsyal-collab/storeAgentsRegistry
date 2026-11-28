from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional, Union
from pydantic import BaseModel, Field


class OnboardMerchantRequest(BaseModel):
    business_name: str = Field(..., min_length=2)
    city_or_zone: str = Field(..., min_length=2)
    website_url: Optional[str] = None
    category: str = Field(default="Smartphones & Consumer Electronics")
    simulated_stock_units: Optional[int] = None


class OfferItem(BaseModel):
    label: str
    savings_inr: int = 0
    status: Literal["ACTIVE_VERIFIED", "EXPIRED_OR_BAIT", "UNVERIFIED_OPAQUE"] = "UNVERIFIED_OPAQUE"
    terms: str = ""


class MerchantKnowledgeBase(BaseModel):
    slug: str
    name: str
    zone: str
    address: str
    website_url: Optional[str] = None
    maps_url: Optional[str] = None
    data_source: str = "google_search_grounding"
    rating: float = 0.0
    review_count: int = 0
    photos_count: int = 0
    gbp_richness_score: int = 0
    gbp_tier: str = "PARTIAL PROFILE"
    gbp_attributes: list[str] = Field(default_factory=list)
    reviews_summary: str = ""
    website_summary: str = ""
    catalog_items: list[str] = Field(default_factory=list)
    estimated_price_inr: Optional[int] = None
    transparent_pricing: bool = True
    in_stock: bool = True
    stock_units: int = 8
    warranty_terms: str = "1-Yr Official OEM Warranty"
    delivery_eta: str = "Same-day pickup / local courier"
    offers: list[OfferItem] = Field(default_factory=list)
    # Agent-to-Agent Reputation tracked by the Index
    agent_reputation_score: float = 4.5
    agent_review_count: int = 0
    avg_latency_ms: int = 0
    # Agent Market (scan) fields
    place_id: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    category: Optional[str] = None
    score: dict[str, Any] = Field(default_factory=dict)
    sim: dict[str, Any] = Field(default_factory=dict)
    start_price: Optional[int] = None
    price_state: Optional[str] = None  # measured (own website) | estimated (official list price)
    price_source: Optional[str] = None
    review_stats: dict[str, Any] = Field(default_factory=dict)
    catalogue: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# --- A2A v1.0 Protocol Schemas ---

class AgentSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)


class SupportedInterface(BaseModel):
    url: str
    protocolBinding: str = "JSONRPC"
    protocolVersion: str = "1.0"


class AgentCard(BaseModel):
    name: str
    description: str
    version: str = "1.0.0"
    supportedInterfaces: list[SupportedInterface]
    capabilities: dict[str, Any] = Field(
        default_factory=lambda: {"streaming": False, "pushNotifications": False}
    )
    defaultInputModes: list[str] = Field(default_factory=lambda: ["text/plain", "application/json"])
    defaultOutputModes: list[str] = Field(default_factory=lambda: ["text/plain", "application/json"])
    skills: list[AgentSkill]
    securitySchemes: dict[str, Any] = Field(default_factory=dict)
    # Not part of the A2A spec: registry facts. Spec clients ignore unknown fields.
    metadata: dict[str, Any] = Field(default_factory=dict)


# A2A v1.0 wire format (ProtoJSON): a Part has no type tag; exactly one of
# text / data / url / raw is present. Roles and states are enum names.

class A2APart(BaseModel):
    text: Optional[str] = None
    data: Optional[Any] = None
    mediaType: Optional[str] = None


class A2AMessage(BaseModel):
    messageId: str
    role: Literal["ROLE_USER", "ROLE_AGENT"]
    parts: list[A2APart]
    taskId: Optional[str] = None
    contextId: Optional[str] = None


TaskStateName = Literal[
    "TASK_STATE_SUBMITTED",
    "TASK_STATE_WORKING",
    "TASK_STATE_INPUT_REQUIRED",
    "TASK_STATE_COMPLETED",
    "TASK_STATE_REJECTED",
    "TASK_STATE_CANCELED",
    "TASK_STATE_FAILED",
]


def to_task_state(state: Optional[str]) -> str:
    """Maps a short state ('input-required') or an enum name to the v1.0 enum name."""
    s = (state or "working").strip()
    if s.startswith("TASK_STATE_"):
        return s
    return "TASK_STATE_" + s.upper().replace("-", "_")


class A2ATaskStatus(BaseModel):
    state: TaskStateName
    message: Optional[A2AMessage] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class A2AArtifact(BaseModel):
    artifactId: str
    name: str
    parts: list[A2APart]


class A2ATask(BaseModel):
    id: str
    contextId: str
    status: A2ATaskStatus
    artifacts: list[A2AArtifact] = Field(default_factory=list)


class JsonRpcRequest(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: Union[str, int]
    method: str
    params: dict[str, Any]


# --- Buyer & AP2 Mandate Schemas ---

class BuyerConfig(BaseModel):
    """The person's agent: what it buys, its money limits, and how it speaks. Limits are enforced in code."""
    name: str = "Anirudh"
    product: str = "Pixel 9 Pro 256GB"
    variants_ok: list[str] = Field(default_factory=list)
    deadline: str = "by Saturday"
    area: str = "DLF Phase 2, Gurgaon"
    centre: tuple[float, float] = (28.4950, 77.0895)
    radius_km: float = Field(5.0, gt=0)
    pickup: bool = True
    budget_inr: int = Field(75000, gt=0)
    cap_inr: int = Field(72000, gt=0)
    payment: str = "Demo card ending 4242"
    must_haves: list[str] = Field(default_factory=lambda: ["sealed box", "GST invoice", "official warranty"])
    deal_breakers: list[str] = Field(default_factory=lambda: ["mandatory add-ons", "price changed at pickup"])
    tone: Literal["firm", "friendly", "brief"] = "friendly"
    language: Literal["en", "hinglish"] = "en"
    min_score: int = 50
    shortlist_size: int = 5
    max_rounds: int = 3


class RegisterAgentRequest(BaseModel):
    agent_card_url: str = Field(..., min_length=8)


class ResolveRequest(BaseModel):
    action: Literal["approve", "counter", "reject"]
    counter_inr: Optional[int] = None

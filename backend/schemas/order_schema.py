from pydantic import BaseModel, Field


class IntradayOrderRequest(BaseModel):
    """A single NSE intraday market order. Quantity is a positive share count."""

    symbol: str = Field(min_length=1)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: int = Field(gt=0)


class ClosePositionRequest(BaseModel):
    """Close one open row. The product decides which book is sold."""

    symbol: str = Field(min_length=1)
    product_type: str = Field(pattern="^(INTRADAY|DELIVERY)$")


class DeliveryOrderRequest(BaseModel):
    """A delivery request. It is not sent to Dhan until Execute."""

    symbol: str = Field(min_length=1)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: int = Field(gt=0)

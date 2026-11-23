from dataclasses import dataclass, field


@dataclass(frozen=True)
class PVPhysicalConfig:
    """Configuration parameters for PV physical estimation.

    Attributes:
        capacity_kwp: Installed PV capacity in kW-peak.
        performance_ratio: System performance ratio (dimensionless, default 0.78).
        inverter_efficiency: Inverter efficiency (dimensionless, default 0.96).
        loss_factor: Additional loss factor (dimensionless, default 0.95).
    """

    capacity_kwp: float = 50.0
    performance_ratio: float = 0.78
    inverter_efficiency: float = 0.96
    loss_factor: float = 0.95

    def __post_init__(self) -> None:
        if self.capacity_kwp < 0:
            raise ValueError("capacity_kwp must be non-negative")
        if not 0 < self.performance_ratio <= 1.0:
            raise ValueError("performance_ratio must be in (0, 1]")
        if not 0 < self.inverter_efficiency <= 1.0:
            raise ValueError("inverter_efficiency must be in (0, 1]")
        if not 0 < self.loss_factor <= 1.0:
            raise ValueError("loss_factor must be in (0, 1]")


@dataclass(frozen=True)
class WTPhysicalConfig:
    """Configuration parameters for wind turbine physical estimation.

    Attributes:
        capacity_kw: Installed wind turbine capacity in kW.
        hub_height_m: Hub height in metres (default 30.0).
        wind_reference_height_m: Anemometer reference height in metres (default 10.0).
        alpha: Wind shear exponent (dimensionless, default 0.14).
        cut_in_speed: Cut-in wind speed in m/s (default 3.0).
        rated_speed: Rated wind speed in m/s (default 12.0).
        cut_out_speed: Cut-out wind speed in m/s (default 25.0).
    """

    capacity_kw: float = 20.0
    hub_height_m: float = 30.0
    wind_reference_height_m: float = 10.0
    alpha: float = 0.14
    cut_in_speed: float = 3.0
    rated_speed: float = 12.0
    cut_out_speed: float = 25.0

    def __post_init__(self) -> None:
        if self.capacity_kw < 0:
            raise ValueError("capacity_kw must be non-negative")
        if self.hub_height_m <= 0:
            raise ValueError("hub_height_m must be positive")
        if self.wind_reference_height_m <= 0:
            raise ValueError("wind_reference_height_m must be positive")
        if not 0 < self.alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")
        if not 0 <= self.cut_in_speed < self.rated_speed < self.cut_out_speed:
            raise ValueError(
                "must satisfy 0 <= cut_in_speed < rated_speed < cut_out_speed"
            )


@dataclass(frozen=True)
class SupplyPhysicalConfig:
    """Aggregated configuration for physical supply estimation.

    Attributes:
        pv: PV physical configuration.
        wt: Wind turbine physical configuration.
    """

    pv: PVPhysicalConfig = field(default_factory=PVPhysicalConfig)
    wt: WTPhysicalConfig = field(default_factory=WTPhysicalConfig)
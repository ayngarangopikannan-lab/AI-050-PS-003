class RefundService:

    def __init__(self, rac_wl_deduction: float = 60.0, rac_wl_cutoff_minutes: int = 30) -> None:
        self.rac_wl_deduction = rac_wl_deduction
        self.rac_wl_cutoff_minutes = rac_wl_cutoff_minutes

    def calculate_refund(
        self,
        fare: float,
        hours_before_departure: float,
        status: str,
        minimum_deduction: float = 0.0,
        quota: str = "GENERAL",
        is_chart_prepared: bool = False,
        auto_wl_cancel: bool = False,
    ) -> float:
        status = status.upper()
        quota = quota.upper()

        if fare <= 0:
            return 0.0

        if auto_wl_cancel and status == "WL":
            return round(float(fare), 2)

        if status in ("RAC", "WL"):
            cutoff_hours = self.rac_wl_cutoff_minutes / 60.0
            if hours_before_departure < cutoff_hours:
                raise ValueError(
                    f"RAC/WL cancellation is only allowed up to {self.rac_wl_cutoff_minutes} minutes before departure"
                )
            return round(max(0.0, float(fare) - self.rac_wl_deduction), 2)

        if status != "CNF":
            raise ValueError("Invalid reservation status")

        # BR-06: No refund for confirmed Tatkal cancellation.
        if quota == "TATKAL":
            return 0.0

        # BR-11: No refund after chart preparation.
        if is_chart_prepared:
            return 0.0

        if hours_before_departure >= 48:
            refund_percentage = 0.75
        elif hours_before_departure >= 12:
            refund_percentage = 0.50
        elif hours_before_departure >= 4:
            refund_percentage = 0.25
        else:
            refund_percentage = 0.0

        if refund_percentage == 0.0:
            return 0.0

        refund = float(fare) * refund_percentage
        refund = max(0.0, refund - minimum_deduction)

        return round(refund, 2)

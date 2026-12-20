class DashboardService:
    def __init__(self, stats_repo):
        self.stats = stats_repo

    def summary(self) -> dict:
        return {
            "users": self.stats.count_users(),
            "tournaments": self.stats.count_tournaments(),
            "tournaments_by_status": self.stats.tournaments_by_status(),
            "registrations": self.stats.count_registrations(),
            "matches_by_status": self.stats.matches_by_status(),
        }
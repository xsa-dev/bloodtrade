from freqtrade.strategy import IStrategy


class Color(IStrategy):
    timeframe = "5m"
    minimal_roi = {}  # noqa: RUF012 - Freqtrade strategy configuration
    threshold = 0.0
    stoploss = -0.99

    def populate_indicators(self, dataframe, metadata):
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        dataframe["enter_long"] = (
            dataframe.close > dataframe.open + self.threshold
        ).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        dataframe["exit_long"] = (dataframe.close < dataframe.open).astype(int)
        return dataframe

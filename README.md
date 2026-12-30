# BloodTrade

A minimal spot backtester written in Blood and a reproducible offline comparison with Freqtrade. **Research only. No live trading.**

[Read the study](STUDY.md) · [Batch measurements](benchmarks/scale.csv) · [Per-setting replay](benchmarks/variants.csv)

We tested 100,000 thresholds on 1,000 synthetic candles. All settings matched on trade count, total fees and closing balance within 1e-8 USDT. The thresholds produce 100 distinct signal patterns. This compares a specialized loop with a general backtesting engine, not two languages or a fleet of live bots.

## Quick start (Linux, Blood 0.0.26, cc, uv)

```sh
uv venv --python 3.12.16
uv pip install -r benchmarks/requirements.lock
.venv/bin/python benchmark.py --sizes 1 10 100 --repeats 3
```

See [reproduction instructions](STUDY.md#reproduction) for the full run.

## Инструкции на русском

Офлайн-сверка Blood 0.0.26 и Freqtrade 2026.11. Из каталога проекта:

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
blood test && blood check && blood lint && blood build -o bloodtrade
.venv/bin/python compare.py
```

`./bloodtrade` принимает через stdin JSON `{"bars":[{"open":100,"close":102}],"fee":0.001}`. Вывод JSON, индексы с нуля, доходность в долях. Одна спотовая long-позиция на 100 USDT из 1000. Зелёная свеча даёт вход, красная выход, исполнение на следующем открытии. На последнем открытии только закрытие. Количество округляется вниз до 8 знаков. Комиссия от оборота с каждой стороны.

`candles.csv` содержит синтетические open,close. Проверка строит 5m OHLCV, задаёт локально параметры рынка BTC/USDT и вызывает Backtesting.backtest. Суммы комиссий эталона вычисляются из ставок, объёмов и цен Freqtrade. Допуск 1e-8. Проверки: базовая, без комиссий, принудительное закрытие, без сигналов, дробный объём. Нет моделирования стопов, проскальзывания, частичных исполнений и биржевых лимитов. Это не проверка прибыльности стратегии.

## Пакетный бенчмарк (Linux, cc, Blood 0.0.26)

```sh
# В чистом клоне:
uv venv --python 3.12.16
uv pip install -r benchmarks/requirements.lock
.venv/bin/python benchmark.py --repeats 3
```

Скрипт собирает Blood с `--opt 1` (обход предупреждения о векторизации Clang 23.1.5) и измеритель на C. По умолчанию сырые замеры сохраняются в `benchmarks/bin/results.csv`, путь можно задать через `--output`. Эталонный запуск: [sample.csv](benchmarks/sample.csv), Apple M1 Max, Linux aarch64 7.3.0-11-1-ARCH, Python 3.12.16, Freqtrade 2026.11. Медианы трёх запусков по каждой метрике:

| Вариантов Color | Движок | Пик RSS, МиБ | CPU, мс | Время, мс |
|---:|:---|---:|---:|---:|
|1|BloodTrade|1,06|0,423|0,507|
|1|Freqtrade|288,48|1279,429|1300,162|
|10|BloodTrade|1,06|0,389|0,432|
|10|Freqtrade|290,16|1693,788|1720,061|
|100|BloodTrade|1,06|0,715|0,890|
|100|Freqtrade|291,09|4443,258|4538,730|

Для каждого размера и повтора запускается один новый процесс каждого движка, порядок чередуется. Внутри процесса варианты выполняются последовательно с отдельным начальным балансом на одних и тех же 1000 синтетических свечах. Порог входа `close - open > (i + 0.5) / 100`, i от 0 до N−1. Проверяем 100−i сделок, совпадение комиссий и конечного баланса до 1e-8 для каждого варианта. При расхождении скрипт завершается с ошибкой.

`wait4` измеряет пик RSS и CPU (user + system), `CLOCK_MONOTONIC` измеряет время от запуска до завершения. CPU % = 100 × CPU / время. Включены запуск, импорты, разбор JSON, подготовка данных, симуляция и вывод сводок. Исключены сборка, генерация входа и сверка. Кэш ОС не сбрасывается. Субмиллисекундные замеры чувствительны к шуму планировщика.

Это не одновременная работа N ботов и не сравнение скорости языков. BloodTrade выполняет узкую симуляцию, Freqtrade загружает весь Python-стек, формирует OHLCV и использует полноценный Backtesting. По этим данным нельзя оценивать память работающего торгового флота.

### Масштабирование до 100 000 вариантов

```sh
.venv/bin/python benchmark.py --sizes 1000 10000 100000 --repeats 1 --output benchmarks/bin/scale.csv
```

Для N > 100 пороги чередуются между 100 интервалами шириной 0,01. Внутри интервала берутся разные промежуточные значения. Каждый вариант запускается заново, без кеширования результата. Пороги уникальны, но на фиксированной истории всего 100 разных наборов сигналов. Ожидается `100 − (i mod 100)` сделок, т.е. 5 050 000 сделок в пакете из 100 000 вариантов. Скрипт проверяет число сделок, комиссии и баланс по каждому варианту и обновляет CSV после каждого проверенного размера. Память включает список входных параметров, сводки и сериализацию JSON, но не постоянное хранение всех сделок. Время большого теста может превышать час.

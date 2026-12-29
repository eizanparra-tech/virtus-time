# Bot de análisis deportivo

Independiente de la app Virtus Time: solo comparte repositorio.

```bash
cd bot-apuestas
pip install -r requirements.txt
python -m bot                  # hasta 3 picks al día, cuota >= 1,50, probabilidad >= 60 %
                               # si no hay, baja a cuota >= 1,25 con probabilidad >= 70 %
python -m bot --cuota-minima 1.1 --minimo 0.8   # más acierto, menos cuota
python -m bot.validar          # examen con cuotas históricas de Bet365
python -m unittest tests.test_bot
```

## Qué hace cada deporte

| | Datos | Probabilidad |
|---|---|---|
| Fútbol (22 ligas europeas) | football-data.co.uk, cuotas de Bet365 | La de la cuota sin margen; el modelo de goles propio se muestra como contraste |
| NBA | ESPN, cuotas de DraftKings | Media entre Elo propio y cuota; resta si es baja el máximo anotador |
| Tenis ATP/WTA | ESPN, sin cuotas | Elo con superficie aproximada por calendario y duelos directos |

En fútbol manda la cuota porque en 8.065 partidos el modelo propio no la mejoró, ni solo ni mezclado.

## Límites

- Ninguna estrategia probada demostró ganar dinero: los resultados caben en el margen de error o son negativos.
- Fútbol: no hay estadísticas ni bajas por jugador (requiere una clave de API-Football).
- NBA: ni la mezcla con la cuota ni el ajuste por bajas están validados; no hay histórico de cuotas.
- La cuota de NBA no es de Bet365: hay que comprobarla allí.
- La escala de NBA se ajustó con todo el histórico, así que no tiene examen independiente.

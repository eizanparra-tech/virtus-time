# Bot de análisis deportivo

Independiente de la app Virtus Time: solo comparte repositorio.

```bash
cd bot-apuestas
pip install -r requirements.txt
python -m bot                      # hasta 3 apuestas seguras al día, próximas 48 h
python -m bot --combinadas         # añade una combinada segura y otra difícil
python -m bot --cuota-minima 1.5   # más cuota, más fallos
python -m bot --partido arsenal    # TODOS los mercados de un partido
python -m bot --solo tenis --dias 7
python -m bot.validar              # examen con el histórico de fútbol
python -m unittest tests.test_bot
```

La primera ejecución descarga el histórico y tarda unos minutos.

## Qué analiza

- **Fútbol, 22 ligas europeas:** ganador, doble oportunidad, goles totales y por equipo, hándicaps, margen
  de victoria, ambos marcan, combinaciones del mismo partido, córners, tiros, tiros a puerta y amarillas.
- **Jugadores de fútbol (Inglaterra, España, Alemania, Italia y Francia, primera división):** tiros, tiros a puerta y faltas.
- **NBA:** ganador, puntos totales y por equipo, hándicap, y puntos, rebotes y asistencias por jugador.
- **Tenis ATP/WTA:** ganador, ganar al menos un set y si se decide en dos sets.

Todo sale de estadísticas. La cuota, si se conoce, solo se muestra y sirve para descartar lo que paga poco.

## Límites

- El mínimo que se muestra (1 / probabilidad) es el punto de equilibrio. Si la casa paga menos, no compensa.
- No hay cuotas de córners, tiros, tarjetas, jugadores ni tenis: se miran a mano en Bet365.
- Las líneas del bot pueden no existir en Bet365.
- Se excluyen "menos de 2,5 goles o menos" y "menos de X tiros": en el histórico salían menos de lo previsto.
- El ajuste NBA por la baja del máximo anotador es una regla sin validar.
- La superficie de tenis se deduce de la fecha. No hay lesiones de fútbol ni de tenis.

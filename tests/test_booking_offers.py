from datetime import datetime

from test_booking_flow import DATOS, NOW, PHONE, Env, texto

from agents.booking import FAIL, fmt_slot
from tools.schedule import LIMA


def _reservar_lunes(env, horas):
    for idx, hora in enumerate(horas):
        env.calendar.book(
            f"bk-lun-{hora}-{idx}",
            "51911111111",
            "HM-FAC-001",
            datetime(2026, 10, 19, hora, 0, tzinfo=LIMA),
        )


def _lineas_viñeta(msg: str) -> list[str]:
    return [linea for linea in msg.splitlines() if "• " in linea]


def test_o1_calendario_vacio(store):
    env = Env(store, '{"service": "PRP facial", "date": null, "time": null}')
    out = env.say("Quiero agendar PRP facial")
    msg = texto(out)
    viñetas = _lineas_viñeta(msg)
    s1 = fmt_slot(datetime(2026, 10, 19, 15, 0, tzinfo=LIMA))
    s2 = fmt_slot(datetime(2026, 10, 19, 16, 0, tzinfo=LIMA))
    s3 = fmt_slot(datetime(2026, 10, 19, 17, 0, tzinfo=LIMA))
    assert "Tengo libre" in msg
    assert "15:00" in msg and "19:00" in msg
    assert len(viñetas) == 3
    assert s1 in viñetas[0]
    assert s2 in viñetas[1]
    assert s3 in viñetas[2]
    assert env.calendar.bookings() == []


def test_o2_horarios_ocupados(store):
    env = Env(store, '{"service": "PRP facial", "date": null, "time": null}')
    _reservar_lunes(env, (15, 16))
    out = env.say("Quiero agendar PRP facial")
    msg = texto(out)
    viñetas = _lineas_viñeta(msg)
    s15 = fmt_slot(datetime(2026, 10, 19, 15, 0, tzinfo=LIMA))
    s16 = fmt_slot(datetime(2026, 10, 19, 16, 0, tzinfo=LIMA))
    s17 = fmt_slot(datetime(2026, 10, 19, 17, 0, tzinfo=LIMA))
    s18 = fmt_slot(datetime(2026, 10, 19, 18, 0, tzinfo=LIMA))
    s_mar15 = fmt_slot(datetime(2026, 10, 20, 15, 0, tzinfo=LIMA))
    assert s15 not in msg
    assert s16 not in msg
    assert len(viñetas) == 3
    assert s17 in viñetas[0]
    assert s18 in viñetas[1]
    assert s_mar15 in viñetas[2]


def test_o3_falta_solamente_la_hora(store):
    env = Env(store, '{"service": "PRP facial", "date": "2026-10-20", "time": null}')
    out = env.say("Quiero agendar PRP facial")
    msg = texto(out)
    viñetas = _lineas_viñeta(msg)
    s1 = fmt_slot(datetime(2026, 10, 19, 15, 0, tzinfo=LIMA))
    s2 = fmt_slot(datetime(2026, 10, 19, 16, 0, tzinfo=LIMA))
    s3 = fmt_slot(datetime(2026, 10, 19, 17, 0, tzinfo=LIMA))
    assert out["intent"] == "booking_needs_info"
    assert len(viñetas) == 3
    assert s1 in viñetas[0]
    assert s2 in viñetas[1]
    assert s3 in viñetas[2]


def test_o4_sin_escritura_ni_pausa(store):
    env = Env(store, '{"service": "PRP facial", "date": null, "time": null}')
    out = env.say("Quiero agendar PRP facial")
    msg = texto(out)
    viñetas = _lineas_viñeta(msg)
    slots = [
        datetime(2026, 10, 19, 15, 0, tzinfo=LIMA),
        datetime(2026, 10, 19, 16, 0, tzinfo=LIMA),
        datetime(2026, 10, 19, 17, 0, tzinfo=LIMA),
    ]
    assert out.get("status") == "active"
    assert "__interrupt__" not in out
    assert env.calendar.bookings() == []
    assert len(viñetas) == 3
    for dt, linea in zip(slots, viñetas):
        assert fmt_slot(dt) in linea
        assert env.calendar.is_free(dt)


def test_o5_dia_lleno(store):
    env = Env(store, '{"service": "PRP facial", "date": null, "time": null}')
    _reservar_lunes(env, (15, 16, 17, 18))
    out = env.say("Quiero agendar PRP facial")
    viñetas = _lineas_viñeta(texto(out))
    assert viñetas
    assert fmt_slot(datetime(2026, 10, 20, 15, 0, tzinfo=LIMA)) in viñetas[0]
    assert all("19/10" not in linea for linea in viñetas)


def test_o6_solo_dos_disponibles(store):
    env = Env(store, '{"service": "PRP facial", "date": null, "time": null}')
    inicios = list(env.deps.schedule.upcoming_starts(NOW))
    for idx, dt in enumerate(inicios[:-2]):
        env.calendar.book(f"o6-{idx}", "51911111111", "HM-FAC-001", dt)
    out = env.say("Quiero agendar PRP facial")
    msg = texto(out)
    viñetas = _lineas_viñeta(msg)
    assert len(viñetas) == 2
    assert fmt_slot(inicios[-2]) in viñetas[0]
    assert fmt_slot(inicios[-1]) in viñetas[1]


def test_o7_calendario_lleno(store):
    env = Env(store, '{"service": "PRP facial", "date": null, "time": null}')
    for idx, dt in enumerate(env.deps.schedule.upcoming_starts(NOW)):
        env.calendar.book(f"o7-{idx}", "51911111111", "HM-FAC-001", dt)
    out = env.say("Quiero agendar PRP facial")
    msg = texto(out)
    assert out["intent"] == "booking_failed"
    assert FAIL in msg
    assert "• " not in msg


def test_o8_colision_posterior(store):
    env = Env(
        store,
        '{"service": "PRP facial", "date": null, "time": null}',
        '{"service": "PRP facial", "date": "2026-10-19", "time": "15:00"}',
    )
    env.say("Quiero agendar PRP facial")
    dt_colision = datetime(2026, 10, 19, 15, 0, tzinfo=LIMA)
    env.calendar.book("col-o8", "51911111111", "HM-FAC-001", dt_colision)
    out = env.say("Quiero el lunes a las 3 de la tarde")
    msg = texto(out)
    assert "__interrupt__" not in out
    assert "ya está ocupado" in msg
    assert fmt_slot(dt_colision) not in msg
    assert len(env.calendar.bookings()) == 1
    assert env.calendar.bookings()[0].phone == "51911111111"


def test_o9_conversacion_completa(store):
    env = Env(
        store,
        '{"service": "PRP facial", "date": null, "time": null}',
        DATOS,
    )
    primero = env.say("Quiero agendar PRP facial")
    assert len(_lineas_viñeta(texto(primero))) == 3
    segundo = env.say("Quiero agendar PRP facial mañana a las 4")
    assert segundo["__interrupt__"]
    final = env.resume({"approved": True})
    assert final["intent"] == "booking_confirmed"
    reservas = env.calendar.bookings()
    assert len(reservas) == 1
    assert reservas[0].phone == PHONE
    assert reservas[0].service_id == "HM-FAC-001"
    assert reservas[0].start == datetime(2026, 10, 20, 16, 0, tzinfo=LIMA)


def test_o10_idempotencia(store):
    env = Env(store, DATOS)
    env.say("Quiero agendar PRP facial mañana a las 4")
    assert env.resume({"approved": True})["intent"] == "booking_confirmed"
    payload = {
        "phone": PHONE,
        "service_id": "HM-FAC-001",
        "start": datetime(2026, 10, 20, 16, 0, tzinfo=LIMA).isoformat(),
    }
    primera = env.deps.tool.invoke(payload)
    segunda = env.deps.tool.invoke(payload)
    assert primera.get("status") == "already_booked"
    assert segunda.get("status") == "already_booked"
    assert len(env.calendar.bookings()) == 1

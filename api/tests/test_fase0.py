"""Fase 0: recalcular() con base vacía o sin histórico suficiente no debe fallar."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.models import Base, ModeloVersion
from ml.modelo import recalcular


def test_recalcular_con_base_vacia_no_falla():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        r = recalcular(s)
        assert r["sin_historico"] is True
        assert "histórico" in r["mensaje"]
        assert s.query(ModeloVersion).count() == 0  # no se registra una versión de modelo inexistente

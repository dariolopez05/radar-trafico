import pytest

from radar.pipeline import Resumen


@pytest.mark.parametrize(
    ("leidos", "esperados", "incompleto"),
    [(100, 100, False), (99, 100, False), (48, 100, True), (48, None, False)],
)
def test_avisa_si_el_video_se_corta(leidos, esperados, incompleto):
    assert Resumen(fotogramas=leidos, esperados=esperados).incompleto is incompleto

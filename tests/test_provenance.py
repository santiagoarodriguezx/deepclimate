import datetime
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.agent.tools.env_tools import EnvironmentalToolKit
from backend.api.routes import get_regional_source_data
from backend.database.models import Base, Observation, RegionalDatum, Station, Variable
from backend.database.repository import EnvironmentalRepository


class ProvenanceContractTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.db.add(Variable(id="PM25", code="PM25", name="PM2.5", unit="µg/m³", category="air"))
        self.db.add(Station(
            id="ST-1", source_id="1", name="Station", code="ST-1", municipality="Medellín",
            latitude=6.2, longitude=-75.5, station_type="air_quality", active=True,
        ))
        self.db.add(Observation(
            station_id="ST-1", variable_id="PM25",
            observed_at=datetime.datetime.utcnow(),
            value=12.0, unit="µg/m³", quality_status="good",
            quality_code="realtime_ok", source="siata_layer_service",
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_latest_observation_is_explicitly_a_point_measurement(self):
        row = EnvironmentalRepository(self.db).get_latest_by_variable("PM25")[0]
        self.assertEqual(row["measurement_type"], "station_observation")
        self.assertEqual(row["provenance"]["spatial_scale"], "point")
        self.assertEqual(row["provenance"]["source"], "siata_layer_service")
        self.assertEqual(row["provenance"]["quality_status"], "good")

    def test_time_series_reports_point_scale_and_sources(self):
        series = EnvironmentalToolKit(self.db).get_time_series("ST-1", "PM25", days=1, aggregation="hour")
        self.assertEqual(series["measurement_type"], "station_observation")
        self.assertEqual(series["provenance"]["spatial_scale"], "point")
        self.assertEqual(series["series"][0]["measurement_type"], "station_observation")

    def test_regional_data_is_never_labelled_as_an_observation(self):
        self.db.add(RegionalDatum(
            source_id="open_meteo", record_type="forecast", variable_id="rain_probability",
            valid_at=datetime.datetime.utcnow() + datetime.timedelta(hours=1),
            vintage_id="v1", issued_at=datetime.datetime.utcnow(),
            value=0.4, unit="probability",
            latitude=6.2, longitude=-75.5,
            spatial_resolution="model grid", temporal_resolution="1 h",
            quality_status="provider_forecast",
        ))
        self.db.commit()

        result = get_regional_source_data(
            source_id="open_meteo", variable_id="rain_probability",
            record_type="forecast", hours=24, limit=10, db=self.db,
        )
        self.assertEqual(result["measurement_type"], "gridded_model")
        self.assertEqual(result["provenance"]["spatial_scale"], "gridded")
        self.assertEqual(result["data"][0]["measurement_type"], "gridded_model")


if __name__ == "__main__":
    unittest.main()

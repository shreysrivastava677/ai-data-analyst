import pytest
from typing import List, Dict, Any

@pytest.fixture
def sample_sales_schema() -> List[Dict[str, Any]]:
    return [
        {
            "dataset_id": "sales_data",
            "columns": [
                {"name": "order_id", "type": "int64"},
                {"name": "customer_id", "type": "int64"},
                {"name": "product_category", "type": "object"},
                {"name": "sales_amount", "type": "float64"},
                {"name": "order_date", "type": "datetime64[ns]"}
            ]
        }
    ]

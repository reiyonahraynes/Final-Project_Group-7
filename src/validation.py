import pandas as pd

class SchemaError(ValueError):
  """the table has missing columns/values or wrong data type"""

class DataQualityError(ValueError):
  """duplicate keys should not happen"""


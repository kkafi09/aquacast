#!/bin/bash
set -e
airflow db migrate
airflow pools set heavy "${POOL_HEAVY_SLOTS:-1}" "spark dan pelatihan ml"
airflow pools set zenodo_download "${POOL_DOWNLOAD_SLOTS:-2}" "unduhan zenodo"
exec airflow standalone

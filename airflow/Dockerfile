FROM apache/airflow:3.4.0-python3.12

ARG AIRFLOW_UID=50000
USER root
# uid sama dengan pemilik data/ di host agar berkas bind mount bisa ditulis; spark juga butuh entri passwd
RUN echo "host:x:${AIRFLOW_UID}:0:host:/home/airflow:/bin/bash" >> /etc/passwd \
 && chown -R ${AIRFLOW_UID}:0 /opt/airflow && chmod g+w /home/airflow
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless libgomp1 curl \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /opt/jars \
 && curl -fsSL -o /opt/jars/postgresql.jar https://repo1.maven.org/maven2/org/postgresql/postgresql/42.7.4/postgresql-42.7.4.jar
ENV JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64

USER airflow
# pip kadang gagal menjangkau pythonhosted lewat ipv6; ulangi per langkah
RUN for i in 1 2 3 4 5 6; do \
      pip install --no-cache-dir hatchling editables "pyspark==4.0.5" "psycopg[binary]>=3.2" \
        pydantic-settings pandas pyarrow scikit-learn xgboost joblib && break; sleep 5; done \
 && python -c "import pyspark, xgboost, sklearn"
COPY --chown=airflow:root pipeline /opt/pipeline
RUN pip install --no-cache-dir --no-deps --no-build-isolation -e /opt/pipeline
ENV PIPELINE_JDBC_JAR=/opt/jars/postgresql.jar

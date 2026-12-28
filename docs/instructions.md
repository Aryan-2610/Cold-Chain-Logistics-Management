#INGESTING DATA

-download dataset from source
-create and ec2 instand >docker container

-create a venv
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

-ingest legacy data

-get mssql extension and connect


--freeing storage
deactivate
rm -rf venv
docker rm -f legacy_mssql
docker rmi mcr.microsoft.com/mssql/server:2022-latest
docker volume rm mssql_data
rm -rf ~/.cache/huggingface/hub/models--BAAI--bge-m3


#PHASE 1
-sop ingestion



##run
./venv/bin/python src/orchestrator.py

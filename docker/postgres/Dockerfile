# PostgreSQL with what search needs: pgvector, and a Ukrainian dictionary (github.com/brown-uk/dict_uk).
FROM --platform=$BUILDPLATFORM python:3.14-slim-trixie AS dictionary
WORKDIR /dictionary
ADD --checksum=sha256:043ae50d3a30beda0d4aa67562fdbee576e2f862eb6120357c1e5ae5ed3d5e9e \
  https://github.com/brown-uk/dict_uk/releases/download/v6.8.6/hunspell-uk_UA_6.8.6.zip dictionary.zip
ADD --checksum=sha256:7bc1985c2a7219cd441a3d2f5c90572736373739199d92d8ceca01da3711081c --chmod=644 \
  https://raw.githubusercontent.com/brown-uk/dict_uk/v6.8.6/distr/postgresql/ukrainian.stop ukrainian.stop
# PostgreSQL would cut words in two at an apostrophe, but it knows that ʼ is a letter.
RUN python -m zipfile -e dictionary.zip . \
  && sed "s/'/ʼ/g" uk_UA.aff > uk_ua.affix \
  && sed "s/'/ʼ/g" uk_UA.dic > uk_ua.dict

FROM pgvector/pgvector:0.8.7-pg18-trixie
COPY --from=dictionary /dictionary/uk_ua.affix /dictionary/uk_ua.dict /dictionary/ukrainian.stop \
  /usr/share/postgresql/18/tsearch_data/

# For docker/backup.sh: rclone sends backups to S3 storage, encrypted, and curl tells a monitor about it.
COPY --from=rclone/rclone:1.76.1 /usr/local/bin/rclone /usr/local/bin/rclone
RUN apt-get update && apt-get install --yes --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

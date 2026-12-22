# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Development container: the system programs behind the commit hooks
FROM node:26.15.0-trixie-slim@sha256:d1bc497dd8ceb2b022365a924f667bca16d1cfe64079911ede70f426a8346818 AS node

FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
# The archive snapshot fixes the version of every package but the certificates it is read with.
ARG SNAPSHOT=20261221T000000Z
# hadolint ignore=DL3008
RUN apt-get update \
  && apt-get install --yes --no-install-recommends ca-certificates \
  && apt-get update --snapshot "$SNAPSHOT" \
  && apt-get install --yes --no-install-recommends --snapshot "$SNAPSHOT" \
    curl git libatomic1 python3 python3-venv shellcheck \
  && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/ /usr/local/
USER 1000

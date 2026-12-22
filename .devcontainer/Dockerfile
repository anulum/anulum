# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Development container: the system programs behind the commit hooks
FROM node:26.10.0-trixie-slim@sha256:930557a230abacbc3f4fd9b8648abf8f4bee1e17cb72195dcdfb2f709bc85b33 AS node

FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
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

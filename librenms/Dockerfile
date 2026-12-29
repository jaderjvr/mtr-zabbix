# LibreNMS oficial + Pillow (imagens com fonte de verdade) + a página "MTR Route" no menu Plugins.
# O mtr já vem na imagem oficial. Construída pelo librenms/install.sh a partir da sua (BASE_IMAGE).
ARG BASE_IMAGE=librenms/librenms:latest
FROM ${BASE_IMAGE}
RUN apk add --no-cache py3-pillow
# Página "MTR Route" no menu Plugins do LibreNMS.
COPY plugin/MtrRoute /opt/librenms/app/Plugins/MtrRoute
RUN chmod -R a+rX /opt/librenms/app/Plugins/MtrRoute

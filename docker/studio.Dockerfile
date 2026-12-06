FROM nginx:1.27-alpine
COPY docker/studio-index.html /usr/share/nginx/html/index.html
COPY docker/studio.conf /etc/nginx/conf.d/default.conf
EXPOSE 80

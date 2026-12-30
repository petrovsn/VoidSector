sudo cp *.service /etc/systemd/system
sudo systemctl daemon-reload
sudo systemctl restart voidsector.service
rm -rf /var/www/voidsector/*
cp -r /root/Games/VoidSector/front01/build/* /var/www/voidsector/
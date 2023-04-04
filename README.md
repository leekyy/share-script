# selenium

## centos7 环境安装 chrome 及 chromedriver

### chrome

1. 添加 yum 源   

```
vim /etc/yum.repos.d/google-chrome.repo
```

添加以下内容
```
[google-chrome]
name=google-chrome
baseurl=http://dl.google.com/linux/chrome/rpm/stable/$basearch
enabled=1
gpgcheck=1
gpgkey=https://dl-ssl.google.com/linux/linux_signing_key.pub
```

2. 安装 

```
yum -y install google-chrome-stable --nogpgcheck
```

3. 其他
 - 查看版本   
    ```
    google-chrome --version
    ```
        
 - 软连接   
    ```
    which google-chrome-stable 
    ln -s 路径 /bin/chrome 
    ```

 - 中文乱码问题   
    ```
    yum -y groupinstall "X Window System"
    yum -y groupinstall chinese-support
    yum -y groupinstall Fonts
    ```

### chromedriver

1. 下载   

```
https://chromedriver.chromium.org/downloads
```

2. 修改权限   

```
chmod -R 777 chromedriver
```

## 运行

```
source ./.venv/bin/activate
pip3 install -r requirements.txt
nohup python3 ~/python/script/main.py -hl -e testing -t > ~/script.log 2>&1 &
```


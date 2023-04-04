import argparse
import json
import os
import random
import signal
import time
from datetime import datetime

import redis
import requests
from dotenv import load_dotenv
from loguru import logger
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.wait import WebDriverWait


class Script:
    TIMEOUT = 24
    USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) ' \
                 'Chrome/91.0.4472.114 Safari/537.36 '
    NETFLIX_LOGIN_URL = 'https://www.netflix.com/login'
    NETFLIX_ACCOUNT_URL = 'https://www.netflix.com/YourAccount'

    def __init__(self):
        # 命令行参数
        self.proxies = None
        self.redis = None
        self.args = self.get_all_args()
        logger.info(f'Script __init__ is ：{self.args}')

        if self.args.env == 'local':
            if not os.path.exists('.env.local'):
                raise Exception('.env.local 文件不存在')

        if self.args.env == 'testing':
            if not os.path.exists('.env.testing'):
                raise Exception('.env.testing 文件不存在')

        if self.args.env == 'production':
            if not os.path.exists('.env.production'):
                raise Exception('.env.production 文件不存在')

        load_dotenv(dotenv_path=f'.env.{self.args.env}', verbose=True, override=True, encoding='utf-8')

        self.options = webdriver.ChromeOptions()

        if self.args.headless or self.args.test:
            self.options.add_argument('--headless')  # 启用无头模式

        self.options.add_argument(f'user-agent={Script.USER_AGENT}')
        self.options.add_experimental_option('excludeSwitches', ['enable-automation'])
        self.options.add_experimental_option('useAutomationExtension', False)
        self.options.add_argument('--disable-extensions')  # 禁用扩展
        self.options.add_argument('--profile-directory=Default')
        self.options.add_argument('--incognito')  # 隐身模式
        self.options.add_argument('--disable-plugins-discovery')
        # self.options.add_argument('--start-maximized')
        self.options.add_argument('--window-size=1366,768')
        self.options.add_argument("--proxy-server=http://127.0.0.1:7890")
        self.options.add_argument('--disable-gpu')  # 谷歌官方文档说加上此参数可减少 bug，仅适用于 Windows 系统
        # 解决 unknown error: DevToolsActivePort file doesn't exist
        self.options.add_argument('--no-sandbox')  # 绕过操作系统沙箱环境
        self.options.add_argument('--disable-dev-shm-usage')  # 解决资源限制，仅适用于 Linux 系统
        self.options.add_argument('--disable-blink-features=AutomationControlled')  # Chrome v88 以上版本正确隐藏浏览器特征
        # self.driver = webdriver.Chrome(service=Service(os.getenv('DRIVER_EXECUTABLE_FILE')), options=self.options)
        executable_path = os.getenv(f'DRIVER_EXECUTABLE_FILE')
        logger.info(f'executable_path is ：{executable_path}')
        self.driver = webdriver.Chrome(executable_path=executable_path, options=self.options)

        # 隐藏无头浏览器特征，增加检测难度
        with open('resources/stealth.min.js') as f:
            stealth_js = f.read()
            self.driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
                'source': stealth_js
            })

        # 通用显式等待实例
        self.wait = WebDriverWait(self.driver, timeout=Script.TIMEOUT, poll_frequency=0.5)

        # 测试无头浏览器特征是否正确隐藏
        if self.args.test:
            logger.info('测试过程将只以无头模式进行')
            logger.info('开始测试无头浏览器特征是否正确隐藏')

            self.get_proxies()
            self.switch_proxies()

            self.driver.get('https://bot.sannysoft.com/')

            time.sleep(3.5)

            filename = 'bot_test.png'
            self.__screenshot(filename, True)

            self.driver.quit()

            logger.info(f'已测试完成，测试结果保存在 {filename}')

            exit(0)

    def find_element_by_id(self, id: str, timeout: int or float = 24.0, ignored_exceptions=None,
                           poll_frequency: int or float or None = None, message: str or None = None,
                           scroll_into_view: bool = False, block: str = 'start') -> WebElement:
        """
        根据 id 查找元素

        元素必须是已加载且可见才能寻到，如若未指定超时时间和异常处理等相关参数，则优先使用前期准备好的 WebDriverWait 实例，不再重复实例化
        :param id:
        :param timeout:
        :param ignored_exceptions:
        :param poll_frequency:
        :param message:
        :param scroll_into_view: 是否将元素滚动到可视范围内
        :param block: 定义垂直对齐方式，仅当 scroll_into_view 为 True 时才有意义，支持 start center end nearest
        :return:
        """
        message = f'查找 id 为 {id} 的元素未果' if not message else message

        if not ignored_exceptions and timeout == Script.TIMEOUT and not poll_frequency:
            el = self.wait.until(EC.visibility_of_element_located((By.ID, id)), message)
        else:
            el = WebDriverWait(self.driver, timeout=timeout, poll_frequency=poll_frequency if poll_frequency else 0.5,
                               ignored_exceptions=ignored_exceptions).until(
                EC.visibility_of_element_located((By.ID, id)), message)

        if scroll_into_view:
            self.scroll_page_until_el_is_visible(el, block)

        return el

    def find_element_by_class_name(self, class_name: str, timeout: int or float = 24.0, ignored_exceptions=None,
                                   poll_frequency: int or float or None = None, message: str or None = None,
                                   scroll_into_view: bool = False, block: str = 'start') -> WebElement:
        """
        根据 class name 查找元素

        元素必须是已加载且可见才能寻到，如若未指定超时时间和异常处理等相关参数，则优先使用前期准备好的 WebDriverWait 实例，不再重复实例化
        :param class_name:
        :param timeout:
        :param ignored_exceptions:
        :param poll_frequency:
        :param message:
        :param scroll_into_view: 是否将元素滚动到可视范围内
        :param block: 定义垂直对齐方式，仅当 scroll_into_view 为 True 时才有意义，支持 start center end nearest
        :return:
        """
        message = f'查找 class name 为 {class_name} 的元素未果' if not message else message

        if not ignored_exceptions and timeout == Script.TIMEOUT and not poll_frequency:
            el = self.wait.until(EC.visibility_of_element_located((By.CLASS_NAME, class_name)), message)
        else:
            el = WebDriverWait(self.driver, timeout=timeout, poll_frequency=poll_frequency if poll_frequency else 0.5,
                               ignored_exceptions=ignored_exceptions).until(
                EC.visibility_of_element_located((By.CLASS_NAME, class_name)), message)

        if scroll_into_view:
            self.scroll_page_until_el_is_visible(el, block)

        return el

    def find_element_by_xpath(self, xpath: str, timeout: int or float = 24.0, ignored_exceptions=None,
                              poll_frequency: int or float or None = None, message: str or None = None,
                              scroll_into_view: bool = False, block: str = 'start') -> WebElement:
        """
        根据 xpath 查找元素

        元素必须是已加载且可见才能寻到，如若未指定超时时间和异常处理等相关参数，则优先使用前期准备好的 WebDriverWait 实例，不再重复实例化
        :param xpath:
        :param timeout:
        :param ignored_exceptions:
        :param poll_frequency:
        :param message:
        :param scroll_into_view: 是否将元素滚动到可视范围内
        :param block: 定义垂直对齐方式，仅当 scroll_into_view 为 True 时才有意义，支持 start center end nearest
        :return:
        """
        message = f'查找 xpath 为 {xpath} 的元素未果' if not message else message

        if not ignored_exceptions and timeout == Script.TIMEOUT and not poll_frequency:
            el = self.wait.until(EC.visibility_of_element_located((By.XPATH, xpath)), message)
        else:
            el = WebDriverWait(self.driver, timeout=timeout, poll_frequency=poll_frequency if poll_frequency else 0.5,
                               ignored_exceptions=ignored_exceptions).until(
                EC.visibility_of_element_located((By.XPATH, xpath)), message)

        if scroll_into_view:
            self.scroll_page_until_el_is_visible(el, block)

        return el

    def scroll_page_until_el_is_visible(self, el: WebElement, block: str = 'start') -> None:
        """
        滚动直到元素可见

        按钮需要滚动直到可见，否则无法点击
        参考：https://developer.mozilla.org/zh-CN/docs/Web/API/Element/scrollIntoView
        :param el:
        :param block: 定义垂直方向的对齐，“start”、“center”、“end”, 或“nearest”之一。默认为 start
        :return:
        """
        self.driver.execute_script('arguments[0].scrollIntoView({{block: "{}"}});'.format(block), el)

    def element_visibility_of(self, xpath: str, verify_val: bool = False,
                              max_num_of_attempts: int = 3, el_wait_time: int = 2) -> WebElement or None:
        """
        元素是否存在且可见
        适用于在已经加载完的网页做检测，可见且存在则返回元素，否则返回 None
        :param xpath:
        :param verify_val: 如果传入 True，则验证元素是否有值，或者 inner HTML 不为空，并作为关联条件
        :param max_num_of_attempts: 最大尝试次数，由于有的元素的值可能是异步加载的，需要多次尝试是否能获取到值，每次获取间隔休眠次数秒
        :param el_wait_time: 等待时间，查找元素最多等待多少秒，默认 2 秒
        :return:
        """
        try:
            # 此处只为找到元素，如果下面不需要验证元素是否有值的话，则使用此处找到的元素
            # 否则下面验值逻辑会重新找到该元素以使用，此处的 el 会被覆盖
            el = self.find_element_by_xpath(xpath, timeout=el_wait_time)

            num = 0
            while True:
                if not verify_val:
                    break

                # 需要每次循环找到此元素，以确定元素的值是否发生变化
                el = self.find_element_by_xpath(xpath, timeout=1)

                if el.tag_name == 'input':
                    val = el.get_attribute('value')
                    if val and len(val) > 0:
                        break
                elif el.text != '':
                    break

                # 多次尝试无果则放弃
                if num > max_num_of_attempts:
                    break
                num += 1

                time.sleep(num)

            return el
        except Exception:
            return None

    def has_unknown_error_alert(self, error_el_xpath: str = '//div[@class="ui-message-contents"]') -> bool:
        """
        页面提示未知错误
        :return:
        """
        error_tips_el = self.element_visibility_of(error_el_xpath, True)
        if error_tips_el:
            # 密码修改成功画面的提示语与错误提示语共用的同一个元素，防止误报
            if 'YourAccount?confirm=password' in self.driver.current_url or 'Your password has been changed' in error_tips_el.text:
                return False

            logger.warning(f'页面出现未知错误：{error_tips_el.text}')

            return True

        return False

    @staticmethod
    def get_all_args():
        """
        获取所有命令行参数
        :return:
        """
        parser = argparse.ArgumentParser(description='参数及其含义', epilog='')

        parser.add_argument('-e', '--env', help='环境配置文件', type=str, choices=['local', 'testing', 'production'],
                            default='local')
        parser.add_argument('-hl', '--headless', help='是否启用无头模式', action='store_true')
        parser.add_argument('-t', '--test', help='测试无头浏览器特征是否正确隐藏', action='store_true')

        return parser.parse_args()

    def __screenshot(self, filename: str, full_page=False):
        """
        截图
        :param filename:
        :param full_page: 仅无头模式支持截取全屏
        :return:
        """
        dir = os.path.dirname(filename)
        if dir and not os.path.exists(dir):
            os.makedirs(dir)

        if full_page:
            if not self.args.headless and not self.args.test:  # 若跟上 -t 参数则默认使用无头模式，可不传 -hl
                raise Exception('仅无头模式支持全屏截图，请跟上 -hl 参数后重试')

            original_size = self.driver.get_window_size()
            required_width = self.driver.execute_script('return document.body.parentNode.scrollWidth')
            required_height = self.driver.execute_script('return document.body.parentNode.scrollHeight')

            self.driver.set_window_size(required_width, required_height)

            self.driver.find_element_by_tag_name('body').screenshot(filename)  # 通过 body 元素截图可隐藏滚动条

            self.driver.set_window_size(original_size['width'], original_size['height'])

            return True

        self.driver.save_screenshot(filename)

        return True

    def change_password_netflix(self, pem, current_password, new_password, pin) -> bool:
        logger.info(f'Netflix login')

        self.driver.delete_all_cookies()

        self.driver.get(Script.NETFLIX_LOGIN_URL)

        time.sleep(1)

        # logger.info(f'page_source is {self.driver.page_source}')

        username_input_el = self.find_element_by_id('id_userLoginId')
        username_input_el.clear()
        username_input_el.send_keys(pem)

        time.sleep(1)

        pwd_input_el = self.find_element_by_id('id_password')
        pwd_input_el.clear()
        pwd_input_el.send_keys(current_password)

        self.find_element_by_class_name('login-button').click()

        time.sleep(2)

        if self.has_unknown_error_alert():
            logger.warning(f'账户无法登录，本次操作将被忽略；账号：{pem};密码： {current_password} ')
            return False
        else:
            logger.success(f'登陆成功；账号：{pem};密码： {current_password} ')

        # try:
        #     WebDriverWait(self.driver, timeout=3, poll_frequency=0.94).until(lambda d: 'browse' in d.current_url)
        # except Exception:
        #     # self.find_element_by_xpath('//a[@data-uia="header-signout-link"]', message='查找登出元素未果')
        #     logger.warning(f'当前账户可能非 Netflix 会员，本次操作将被忽略；')
        #     return False

        logger.info(f'current_url is ：{self.driver.current_url}')
        if 'browse' in self.driver.current_url:

            is_choose_profile = True
            try:
                self.find_element_by_xpath('//ul[@class="choose-profile"]', timeout=5)
            except TimeoutException:
                is_choose_profile = False
                pass

            logger.info(f'is_choose_profile : {is_choose_profile}')

            if is_choose_profile:
                is_pin = True
                try:
                    self.find_element_by_xpath('//ul[@class="choose-profile"]/li[1]/div/svg', timeout=5)
                except TimeoutException:
                    is_pin = False
                    pass

                master_user = self.find_element_by_xpath('//ul[@class="choose-profile"]/li[1]')

                logger.info(f'进入用户选择页面')
                master_user.click()

                if is_pin:
                    logger.info(f'进入PIN码输入页面')
                    pin_number_0_el = self.find_element_by_xpath('//input[@data-uia="pin-number-0"]')
                    pin_number_1_el = self.find_element_by_xpath('//input[@data-uia="pin-number-1"]')
                    pin_number_2_el = self.find_element_by_xpath('//input[@data-uia="pin-number-2"]')
                    pin_number_3_el = self.find_element_by_xpath('//input[@data-uia="pin-number-3"]')

                    pin_number_0_el.clear()
                    pin_number_0_el.send_keys(list(str(pin))[0])
                    time.sleep(1)

                    pin_number_1_el.clear()
                    pin_number_1_el.send_keys(list(str(pin))[1])

                    time.sleep(1)
                    pin_number_2_el.clear()
                    pin_number_2_el.send_keys(list(str(pin))[2])

                    time.sleep(1)
                    pin_number_3_el.clear()
                    pin_number_3_el.send_keys(list(str(pin))[3])

                    is_have_pin_prompt = True
                    try:
                        self.find_element_by_xpath(xpath='//h1[@class="profile-pin-prompt-invalid"]', timeout=5)
                    except TimeoutException:
                        is_have_pin_prompt = False
                        pass

                    if is_have_pin_prompt:
                        pin_prompt = self.find_element_by_xpath(xpath='//h1[@class="profile-pin-prompt-label"]',
                                                                timeout=5)
                        logger.info(f'PIN 错误；本次操作将被忽略；页面显示：{pin_prompt.text}')
                        return False
                    else:
                        logger.info(f'进入首页')
                else:
                    logger.info(f'进入首页')
            else:
                logger.info(f'进入首页')
                pass

            time.sleep(2)

            self.driver.get(Script.NETFLIX_ACCOUNT_URL)
            time.sleep(2)

            logger.info(f'current_url is ：{self.driver.current_url}')
            if 'YourAccount' in self.driver.current_url:
                logger.info(f'进入账户信息页面成功')
            else:
                logger.info(f'进入账户信息页面失败')
                return False

            # profile_link = self.find_element_by_class_name('account-dropdown-button', message='查找用户元素未果')
            # profile_link.click()
            # time.sleep(1)
            #
            # account_button = self.find_element_by_xpath('//ul[@class="account-links sub-menu-list"]/li[4]',
            #                                             message='查找账户按钮元素未果')
            # account_button.click()
            # time.sleep(2)

            change_password_button = self.find_element_by_xpath('//a[@data-uia ="account-password-link"]',
                                                                message='查找登出元素未果')
            change_password_button.click()
            time.sleep(2)

            current_password_input_el = self.find_element_by_id('id_currentPassword')
            current_password_input_el.clear()
            current_password_input_el.send_keys(current_password)
            time.sleep(1)

            new_password_input_el = self.find_element_by_id('id_newPassword')
            new_password_input_el.clear()
            new_password_input_el.send_keys(new_password)
            time.sleep(1)

            confirm_password_input_el = self.find_element_by_id('id_confirmNewPassword')
            confirm_password_input_el.clear()
            confirm_password_input_el.send_keys(new_password)
            time.sleep(1)

            save_button_el = self.find_element_by_id('btn-save')
            save_button_el.click()

            time.sleep(10)

            return True
        else:
            time.sleep(10)

            return False

    def run(self):
        self.get_proxies()

        redis_pool = redis.ConnectionPool(host=os.getenv('REDIS_HOST'), port=os.getenv('REDIS_PORT'),
                                          password=os.getenv('REDIS_PASSWORD'), db=os.getenv('REDIS_DB'),
                                          decode_responses=True)
        self.redis = redis.Redis(connection_pool=redis_pool)

        # self.task()

        index = 0
        while True:
            index = index + 1
            logger.info(f'index：{index}')

            if index % 5 == 0 or index == 1:
                logger.info(f'更换节点')
                self.switch_proxies()

            result = self.task()
            # logger.info(f'result：{result}')

            time.sleep(10)

    def task(self):
        now = datetime.now()
        ts = now.strftime("%Y-%m-%d %H:%M:%S")
        logger.info(f'任务执行时间：{ts}')

        task = self.redis.lindex(os.getenv("REDIS_KEY"), 0)
        logger.info(f'task is : ：{task}')

        if task:
            task_json = json.loads(task)
            logger.info(f'暂有任务；任务参数：{task_json}')

            result = False
            if task_json['name'] == 'NETFLIX':
                result = Script.change_password_netflix(
                    pem=task_json["pem"],
                    current_password=task_json["current_password"],
                    new_password=task_json["new_password"],
                    pin=task_json["pin"])
            if task_json['name'] == 'Disney_Plus':
                pass
            if task_json['name'] == 'HBO':
                pass
            if task_json['name'] == 'hulu':
                pass
            if task_json['name'] == 'YouTube':
                pass
            if task_json['name'] == 'Spotify':
                pass
            if task_json['name'] == 'Prime_Video':
                pass
            if task_json['name'] == 'Apple':
                pass
            if task_json['name'] == 'Apple_Music':
                pass
            if task_json['name'] == 'Paramount_Plus':
                pass

            if result:
                logger.success(
                    f'修改密码成功；id：{task_json["id"]};账号：{task_json["pem"]}；密码：{task_json["new_password"]} ;')
                self.notify_server(id=task_json["id"], secret=task_json["new_password"])
            else:
                logger.warning(
                    f'修改密码失败；id：{task_json["id"]};账号：{task_json["pem"]}；密码：{task_json["new_password"]} ;')

            self.redis.lpop(os.getenv("REDIS_KEY"))

            return result
        else:
            sleep_time = os.getenv(f'SLEEP_TIME', default=60)
            logger.info(f'暂无任务;等待{sleep_time}秒;')
            time.sleep(int(sleep_time))
            pass

    def get_proxies(self):
        logger.info(f'初始化：获取节点')
        url = "http://" + os.getenv("CLASH_HOST") + ":" + os.getenv("CLASH_PORT") + "/proxies"

        payload = {}
        headers = {}

        response = requests.request("GET", url, headers=headers, data=payload)
        if response.status_code != 200:
            logger.info(f'初始化：获取失败')
        else:
            logger.info(f'初始化：获取成功')
            response_json = json.loads(response.text)
            # logger.info(f'get_proxies response_json is : {response_json}')
            self.proxies = response_json

    def switch_proxies(self):
        logger.info(f'开始切换节点')

        proxies = []

        for x in self.proxies['proxies']['Netflix']['all']:
            if '香港' in x or '台湾' in x or '美国' in x:
                proxies.append(x)

        # logger.info(f'proxies is ：{proxies}')

        select_proxies = random.choice(proxies)
        # logger.info(f'select_proxies is ：{select_proxies}')

        url = "http://" + os.getenv("CLASH_HOST") + ":" + os.getenv("CLASH_PORT") + "/proxies/Proxy"

        payload = json.dumps({
            "name": select_proxies
        })
        headers = {
            'Content-Type': 'application/json'
        }

        response = requests.request("PUT", url, headers=headers, data=payload)
        # logger.info(f'switch_proxies response status_code is : {response.status_code}')

        if response.status_code != 204:
            response_json = json.loads(response.text)
            logger.info(f'切换节点失败； 原因：{response_json["message"]}')
        else:
            logger.info(f'切换节点成功； 当前节点：{select_proxies}')

        time.sleep(10)

    @staticmethod
    def notify_server(id, secret):
        url = os.getenv('NOTIFY_URL')

        payload = json.dumps({
            "id": id,
            "secret": secret,
        })
        headers = {
            'Content-Type': 'application/json'
        }

        response = requests.request("POST", url, headers=headers, data=payload)
        response_json = json.loads(response.text)
        logger.info(f'notify_server response is : {response_json}')

        time.sleep(10)


if __name__ == '__main__':
    logger.add("runtime.log", rotation='00:00')

    name = 'chrome'
    for line in os.popen("ps ax | grep " + name + " | grep -v grep"):
        fields = line.split()
        logger.info(f'fields is : {fields}')

        # extracting Process ID from the output
        pid = fields[0]

        # terminating process
        os.kill(int(pid), signal.SIGKILL)

    logger.info("Process Successfully terminated")

    Script = Script()

    Script.run()

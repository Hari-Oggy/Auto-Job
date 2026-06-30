import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options

options = Options()
options.add_argument('--headless')
driver = webdriver.Chrome(options=options)

driver.get('https://infopark.in/company-jobs/details/312/24396')
time.sleep(2)
print("INFOPARK DETAILS:\n", driver.find_element(By.TAG_NAME, 'body').text[:1000])

driver.get('https://technopark.in/job-details/31057?job=Senior%20Embedded%20System%20engineer%20(3%20-4%20Years)')
time.sleep(2)
print("TECHNOPARK DETAILS:\n", driver.find_element(By.TAG_NAME, 'body').text[:1000])

driver.quit()

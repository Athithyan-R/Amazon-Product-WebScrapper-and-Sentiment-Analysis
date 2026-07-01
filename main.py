import sys
import pandas as pd
import time
import matplotlib
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QLabel, QLineEdit, 
    QProgressBar, QMessageBox, QHBoxLayout
)
from PyQt5.QtGui import QPalette, QLinearGradient, QColor, QFont
from PyQt5.QtCore import Qt, QThread, pyqtSignal
import matplotlib.pyplot as plt
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import Select
from selenium.webdriver.common.by import By
from bs4 import BeautifulSoup
import subprocess

matplotlib.use('Agg')  # Use Agg backend to avoid Tkinter dependency

# Background Web Scraper Thread
class ScraperThread(QThread):
    progress_signal = pyqtSignal(int)
    finished_signal = pyqtSignal(str, str)  # Pass CSV & image file paths

    def __init__(self, keyword):
        super().__init__()
        self.keyword = keyword
        self.csv_filename = f"{self.keyword}_laptops_with_sentiment.csv"
        self.img_filename = f"{self.keyword}_sentiment_distribution_by_brand.png"

    def run(self):
        options = webdriver.ChromeOptions()
        options.headless = True
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        all_product_list = []

        for page_num in range(0, 21):  
            url = f"https://www.amazon.in/s?k={self.keyword}&page={page_num}"
            driver.get(url)
            time.sleep(3)

            try:
                Select(driver.find_element(By.ID, 's-result-sort-select')).select_by_visible_text('Price: High to Low')
                time.sleep(3)
            except Exception:
                continue

            soup = BeautifulSoup(driver.page_source, "html.parser")
            products = soup.find_all("div", {"data-component-type": "s-search-result"})

            for product in products:
                try:
                    name = product.h2.text.strip()
                    brand = name.split()[0]
                    price = product.find("span", {"class": "a-price-whole"}).text.strip() if product.find("span", {
                        "class": "a-price-whole"}) else "Not Available"
                    rating = product.find("span", {"class": "a-icon-alt"}).text.strip() if product.find("span", {
                        "class": "a-icon-alt"}) else "No Rating"
                    link = f"https://www.amazon.in{product.find('a', {'class': 'a-link-normal'})['href']}"

                    all_product_list.append(
                        {"Brand": brand, "Product Name": name, "Price": price, "Rating": rating, "Product Link": link})
                except Exception:
                    continue

            self.progress_signal.emit(int((page_num / 20) * 100))

        driver.quit()

        df = pd.DataFrame(all_product_list)

        def analyze_sentiment(rating):
            if rating in ["No Rating", "Not Available"]:
                return "No Rating"
            try:
                rating_value = float(rating.split()[0])
                return "Positive" if rating_value >= 4.0 else "Neutral" if rating_value >= 2.5 else "Negative"
            except ValueError:
                return "No Rating"

        df['Sentiment'] = df['Rating'].apply(analyze_sentiment)
        df.to_csv(self.csv_filename, index=False)

        sentiment_by_brand = df.groupby(['Brand', 'Sentiment']).size().unstack(fill_value=0)
        sentiment_by_brand.plot(kind='bar', stacked=True, color=["#66b3ff", "#99ff99", "#ff6666", "#d3d3d3"], figsize=(12, 8))
        plt.xlabel("Number of Products")
        plt.ylabel("Brand")
        plt.title("Sentiment Distribution by Brand")
        plt.legend(title='Sentiment')
        plt.tight_layout()
        plt.savefig(self.img_filename)

        self.finished_signal.emit(self.csv_filename, self.img_filename)

# Main UI Window
class ScraperApp(QWidget):
    def __init__(self):
        super().__init__()
        self.csv_filename = ""
        self.img_filename = ""
        self.initUI()

    def initUI(self):
        self.setWindowTitle("Amazon Web Scraper")
        self.setGeometry(100, 100, 500, 350)
        self.setStyleSheet("background-color: #2c3e50; color: white;")

        palette = QPalette()
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0.0, QColor("#1abc9c"))
        gradient.setColorAt(1.0, QColor("#3498db"))
        palette.setBrush(QPalette.Window, gradient)
        self.setPalette(palette)

        layout = QVBoxLayout()

        self.title_label = QLabel("Amazon Web Scraper")
        self.title_label.setFont(QFont("Arial", 16, QFont.Bold))
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        self.label = QLabel("Enter Keyword:")
        self.label.setFont(QFont("Arial", 12))
        layout.addWidget(self.label)

        self.input_field = QLineEdit(self)
        self.input_field.setFont(QFont("Arial", 12))
        self.input_field.setStyleSheet("padding: 5px; border-radius: 5px; border: 1px solid #ecf0f1;")
        layout.addWidget(self.input_field)

        self.start_button = QPushButton("Start Scraping")
        self.start_button.setFont(QFont("Arial", 12, QFont.Bold))
        self.start_button.setStyleSheet("background-color: #27ae60; color: white; padding: 8px; border-radius: 5px;")
        self.start_button.clicked.connect(self.start_scraping)
        layout.addWidget(self.start_button)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setAlignment(Qt.AlignCenter)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #2980b9;
                border-radius: 5px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #f39c12;
                width: 10px;
            }
        """)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Arial", 10))
        self.status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_label)

        # Buttons for CSV & Visualization
        self.buttons_layout = QHBoxLayout()

        self.csv_button = QPushButton("View CSV Data")
        self.csv_button.setFont(QFont("Arial", 12))
        self.csv_button.setStyleSheet("background-color: #2980b9; color: white; padding: 8px; border-radius: 5px;")
        self.csv_button.clicked.connect(self.open_csv)
        self.csv_button.setVisible(False)
        self.buttons_layout.addWidget(self.csv_button)

        self.visual_button = QPushButton("Show Visualization")
        self.visual_button.setFont(QFont("Arial", 12))
        self.visual_button.setStyleSheet("background-color: #e74c3c; color: white; padding: 8px; border-radius: 5px;")
        self.visual_button.clicked.connect(self.show_visual)
        self.visual_button.setVisible(False)
        self.buttons_layout.addWidget(self.visual_button)

        layout.addLayout(self.buttons_layout)
        self.setLayout(layout)

    def start_scraping(self):
        keyword = self.input_field.text().strip()
        if not keyword:
            QMessageBox.warning(self, "Input Error", "Please enter a keyword.")
            return

        self.start_button.setEnabled(False)
        self.status_label.setText("Scraping in progress...")

        self.scraper_thread = ScraperThread(keyword)
        self.scraper_thread.progress_signal.connect(self.progress_bar.setValue)
        self.scraper_thread.finished_signal.connect(self.scraping_finished)
        self.scraper_thread.start()

    def scraping_finished(self, csv_filename, img_filename):
        self.csv_filename = csv_filename
        self.img_filename = img_filename
        self.status_label.setText("Scraping Complete!")
        self.start_button.setEnabled(True)
        self.csv_button.setVisible(True)
        self.visual_button.setVisible(True)

    def open_csv(self):
        if os.path.exists(self.csv_filename):
            os.startfile(os.path.abspath(self.csv_filename))
        else:
            QMessageBox.warning(self, "Error", "CSV file not found.")

    def show_visual(self):
        if os.path.exists(self.img_filename):
            os.startfile(os.path.abspath(self.img_filename))
        else:
            QMessageBox.warning(self, "Error", "Image file not found.")

app = QApplication(sys.argv)
window = ScraperApp()
window.show()
sys.exit(app.exec_())

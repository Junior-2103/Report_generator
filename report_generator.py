from logging import (getLogger,StreamHandler,FileHandler,Formatter)
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from configparser import ConfigParser
from email.mime.text import MIMEText
from argparse import ArgumentParser
from dotenv import load_dotenv
from datetime import datetime
from pandas import DataFrame
from sqlite3 import connect
from textwrap import dedent
from json import (dumps,dump)
from os import (path,getenv)
from requests import get
from smtplib import SMTP
from time import sleep
from sys import exit
import schedule

class ReportGenerator:

    def __init__(self,config_file='config.ini'):
        load_dotenv()
        self.FALLBACK_PRODUCT = [
            {'id':1,'price':125.24,'rating':{'count':120,'rate':5.8},'title':'Product1','category':'electronics'},
            {'id':2,'price':78.99,'rating':{'count':170,'rate':2.5},'title':'Product2','category':'electronics'},
            {'id':3,'price':100.0,'rating':{'count':160,'rate':7.9},'title':'Product3','category':'jewelery'},
        ]
        self.LEVELS = {
            'CRITICAL':50,
            'ERROR':40,
            'WARNING':30,
            'INFO':20,
            'DEBUG':10,
            'NOTSET':0,
        }

        self.config = self.read_config(config_file)

        # Configurações
        self.URL = self.config['API']['URL']
        self.USE_FALLBACK = self.config.getboolean('API','USE_FALLBACK')
        self.CSV_FILENAME = self.config['CONFIG']['CSV_FILENAME']
        self.JSON_FILENAME = self.config['CONFIG']['JSON_FILENAME']
        self.DB_FILENAME = self.config['CONFIG']['DB_FILENAME']
        self.LOG_FILENAME = self.config['CONFIG']['LOG_FILENAME']
        self.LOGGER_LEVEL = self.LEVELS.get(self.config['CONFIG']['LOGGER_LEVEL'],self.LEVELS['INFO'])
        self.ENCODING = self.config['EMAIL']['ENCODING']

        self.logger = self.create_logger()
        self.products = self.get_products()
        self.value = sum(product['price'] for product in self.products if product.get('category') == 'electronics')

    def read_config(self,config_file:str):
        """
        Lê os parâmetros do arquivo .ini e retorna eles em um ConfigParser.
        Args:
            config_file (str): Local do arquivo .ini.
        Returns:
            config (ConfigParser): Para pegar os parâmetros do arquivo.
        Raises:
            FileNotFoundError: Se o arquivo não existir.
        """
        if path.exists(config_file):
            config = ConfigParser()
            config.read(config_file)
            return config
        else:
            raise FileNotFoundError(f'Arquivo {config_file} não encontrado')

    def create_logger(self):
        """
        Cria o logger para usar o log para debugar o código.
        Returns:
            logger (Logger): a
        """
        logger = getLogger(__name__)
        logger.setLevel(self.LOGGER_LEVEL)
        
        console_handler = StreamHandler()
        console_handler.setLevel(self.LOGGER_LEVEL)

        file_handler = FileHandler(self.LOG_FILENAME)
        file_handler.setLevel(self.LOGGER_LEVEL)

        # 10:21:30 - Info - Olá mundo
        formatter = Formatter('%(asctime)s - %(levelname)s - %(message)s')
        console_handler.setFormatter(formatter)
        file_handler.setFormatter(formatter)

        if not logger.hasHandlers():
            logger.addHandler(console_handler)
            logger.addHandler(file_handler)

        return logger

    def get_products(self):
        """
        Pega os dados da API e retorna os produtos da venda.
        Returns:
            products (list[dict]): Lista de produtos da venda
        Raises:
            Exception: Usa fallback se USE_FALLBACK = True, senão para o código.
        """
        try:
            response = get(self.URL)
            if response.status_code != 200:
                for i in range(3):
                    self.logger.info(f'Falha na API, tentando novamente! {i+1}')
                    response = get(self.URL)
                    if response.status_code == 200:
                        break
                    sleep(i**2)

                else:
                    self.logger.error(f'API falhou com o status code: {response.status_code}')
                    raise Exception(f'status code: {response.status_code}')
            products = response.json()
            self.logger.info('Produtos recebidos.')

        except Exception as e:
            if self.USE_FALLBACK:
                self.logger.error(f'API falhou: {e}')
                self.logger.info('Caregando dados antigos...')
                results = self.execute_sql('SELECT products FROM relatorios ORDER BY data DESC LIMIT 1')
                if results:
                    products_str = products[0][0]
                    products = dumps(products_str)
                    self.logger.info('Dados carregados com sucesso!')
                else:
                    self.logger.info('Dados antigos do DataBase não existentes - Usando fallback Hardcoded.')
                    products = self.FALLBACK_PRODUCT
            else:
                self.logger.warning(f'Api falhou!: {e}, e está sem fallback, parando o programa...')
                exit(1)


        return products

    def build_relatorio(self):
        """Gera o relatório em CSV e JSON para anexar ao email."""

        eletronic_products = [i for i in self.products if i.get('category') == 'electronics']
        df = DataFrame(eletronic_products,columns=['id','title','category','price'])
        df.to_csv('relatorio.csv',index=False)
        self.logger.info('Relatório em CSV feito!')
        
        with open('relatorio.json','w') as file:
            dump({'total_vendas_eletronicos':self.value},file)
        self.logger.info('Relatório em JSON feito!')

    def send_email(self,subject:str,email_text:str):
        """
        Envia o email com anexos do relatorio em CSV e JSON para o email em 'EMAIL_TO' no .env
        Args:
            subject (str): Assunto do texto
            email_text (str): Conteúdo do email.
        Raises:
            Exception: Erro ao enviar o email
        """
        try:
            text = email_text

            msg = MIMEMultipart()
            msg['Subject'] = subject
            msg['From'] = getenv('EMAIL_FROM')
            msg['To'] = getenv('EMAIL_TO')
            password = getenv('EMAIL_PASSWORD')

            msg.attach(MIMEText(text,'html'))

            for file in [self.CSV_FILENAME,self.JSON_FILENAME]:
                if path.exists(file):
                    with open(file,'rb') as f:
                        attach = MIMEApplication(f.read(),file.split('.')[-1])
                        attach.add_header('Content-Disposition', 'attachment', filename=file)
                        msg.attach(attach)
                    self.logger.info(f'{file} anexado ao email com sucesso!')
                else:
                    self.logger.error(f'O arquivo {file} não foi encontrado')
            s = SMTP('smtp.gmail.com',587)
            s.starttls()

            s.login(msg['From'],password)
            s.sendmail(msg['From'],msg['To'],msg.as_string().encode(self.ENCODING))
            s.quit()
            self.logger.info('Email enviado!')
        except Exception as e:
            self.logger.error(f'Erro {e} ao enviar o email')

        
    def execute_sql(self,command:str,params:list=[]):
        """
        Executa os comandos sql no DataBase e retorna os informações.
        Args:
            command (str): Comando sql
            params (list, optional): Parâmetros do comando sql. Defaults: [].
        Return:
            cur.fetchall: Resultado do comando em sql.
        """
        with connect(self.DB_FILENAME) as conn:
            cur = conn.cursor()
            cur.execute(command,params)
            conn.commit()
            return cur.fetchall()

    def save_to_db(self):
        """
        Salva os dados dos produtos para um DataBase com SQLite3.
        Raises:
            Exception: Erro ao salvar os dados no DataBase.
        """
        
        self.logger.info('Salvando no DataBase...')
        try:
            self.execute_sql('CREATE TABLE IF NOT EXISTS relatorios (data DATE, total FLOAT, products JSON)')
            self.execute_sql('INSERT INTO relatorios VALUES (?,?,?)',params=[datetime.now().isoformat(),self.value,dumps(self.products)])
            self.logger.info('Dados salvos no banco de dados com sucesso!')
        except Exception as e:
            self.logger.error(f'Erro {e}, ao tentar salvar os dados')

    def run(self):
        """Roda o código principal do programa."""
        self.logger.info('Iniciando schedule...')

        self.save_to_db()

        self.build_relatorio()
        self.send_email(
            'Relatório do Mês',
            f'''
            <h1>Relatório Mensal</h1>
            <p>Esse é um relatório automatizado!<br> O valor total das vendas foi de: {self.value}</p>
            ''',
        )
        self.logger.info(f'Soma total: {self.value}')

def generate_readme():
    """Gera o arquivo README.md."""
    README = dedent("""
        # Report Generator
        
        ## Setup
        - Instale as dependências com: `pip install -r requirements.txt`
        - Configure config.ini: [API], [CONFIG], [EMAIL]
        - Configure .env: EMAIL_PASSWORD (senha do app), EMAIL_FROM, EMAIL_TO
        
        ## Run
        - Normal: `python report_generator.py` (Roda todo dia ás 08:00)
        - Manual: `python report_generator.py --run-now` (Roda uma vez)
        - Gerar Docs: `python report_generator.py --docs` (Gera README.md)
        
        ## Configs
        - config.ini: URL, USE_FALLBACK filenames, etc.
        - .env: Creds de email
        
        ## Tests 
        - `python -m unittest test_report_generator.py`

    """)
    with open('README.md','w',encoding='utf-8') as file:
        file.write(README)


if __name__ == '__main__':
    parser = ArgumentParser('Report Generator')
    parser.add_argument('--run-now',action='store_true',help='Executa o código principal só uma vez')
    parser.add_argument('--docs',action='store_true',help='Gera o arquivo README.md')
    args = parser.parse_args()

    if args.run_now:
        report_generator = ReportGenerator()
        report_generator.run()
    elif args.docs:
        generate_readme()
    else:
        schedule.every().day.at('08:00').do(lambda: ReportGenerator().run()) # .minutes.do(main)
        while True:
            schedule.run_pending()
            sleep(60)
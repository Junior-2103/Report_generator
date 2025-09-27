from report_generator import ReportGenerator
from unittest.mock import Mock,patch
import unittest
import json
import os
class TestReportGenerator(unittest.TestCase):
    def setUp(self):
        self.report_generator = ReportGenerator('tests/test_config.ini')

    @patch('requests.get')
    def test_get_products(self,mock_get):
        mock_response = Mock()
        response_api = [
            {'id':10,'price':125.24,'rating':{'count':-1,'rate':5.8},'title':'Product1','category':'electronics'},
            {'id':7,'price':None,'rating':{'count':160,'rate':7.9},'title':'Product3','category':'jewelery'},
        ]
        mock_response.status_code = 200
        mock_response.json.return_value = response_api
        mock_get.return_value = mock_response

        products = self.report_generator.get_products()
        self.assertEqual(len(products),2)
        self.assertEqual(products[0]['id'],10)
        
    def test_sum_products(self):
        products = [
            {'id':1,'price':0.1,'rating':{'count':150,'rate':5.8},'title':'Product1','category':'electronics'},
            {'id':2,'price':2.5,'rating':{'count':130,'rate':7.9},'title':'Product2','category':'electronics'},
            {'id':3,'price':3,'rating':{'count':120,'rate':6.5},'title':'Product3','category':'jewelery'},
        ]
        value = sum(product['price'] for product in products if product.get('category') == 'electronics')
        self.assertEqual(value,2.6)

    def test_save_on_db(self):
        self.report_generator.save_to_db()
        self.assertTrue(os.path.exists(self.report_generator.DB_FILENAME),'Arquivo nao criado')


if __name__ == "__main__":
    unittest.main()
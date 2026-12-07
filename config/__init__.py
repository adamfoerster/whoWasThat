import pymysql

# PyMySQL no lugar do mysqlclient (não exige libs C do MySQL instaladas).
pymysql.install_as_MySQLdb()

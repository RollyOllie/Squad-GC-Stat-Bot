### How to run Bot

You must add a table to your MySQL DB. This table will be for the /link command. 

Table should be titled `discord_link` with 2 columns. One column should be `discord_id` with data type `varchar(100)` and the other should be  `steam64_id` with data type `varchar(100)`.

Update params in config.py, get required python modules from requirements.txt, and run with any version of Python 3.9 +
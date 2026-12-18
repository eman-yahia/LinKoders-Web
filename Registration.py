import csv
def create_user(Name , Email , id):
    file = open("Accounts.csv" , "a" , newline='')
    writer = csv.writer(file)
    if "@zewailcity.edu.eg" in Email.lower():
        writer.writerow([Name.lower().strip() , Email.lower().strip() , id])
        return True
    else:
        print("Email not recognized please try again")
        return False
    file.close()

def check_dupacc(Email , id):
    file = open("Accounts.csv" ,"r")
    reader = csv.reader(file)
    next(reader)
    for row in reader :
        if Email.lower() in row[1] or id in row[2]:
            print("You are already registered try to log in")
            return False
            break
    else:
        return True
    file.close()

def login(Email , id):
    file = open("Accounts.csv" ,"r")
    reader = csv.reader(file)
    next(reader)
    for row in reader :
        if Email.lower() == row[1].lower() and id == row[2]:
            return True
            break
    else:
        return False
    file.close()
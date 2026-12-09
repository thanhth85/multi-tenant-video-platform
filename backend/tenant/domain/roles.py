"""Tenant role codes. Platform roles stay in CommonDB functions."""
TENANT_ROLES = {1:'manager',2:'operator',3:'viewer',4:'billing'}
ROLE_CODES = {name:code for code,name in TENANT_ROLES.items()}

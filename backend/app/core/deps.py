from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.security import verify_account, verify_guest, verify_staff_manager


def client_address(request: Request) -> str:
    return request.client.host if request.client else "-"


def guest_id(authorization: Annotated[str | None, Header()] = None):
    return verify_guest(authorization)


def guest_identity(authorization: Annotated[str | None, Header()] = None):
    return verify_guest(authorization, include_identity=True)


def staff_id(authorization: Annotated[str | None, Header()] = None):
    return verify_account(authorization, "STAFF")["id"]


def staff_account(authorization: Annotated[str | None, Header()] = None):
    return verify_account(authorization, "STAFF")


def staff_manager_id(authorization: Annotated[str | None, Header()] = None):
    return verify_staff_manager(authorization)["id"]


def kitchen_id(authorization: Annotated[str | None, Header()] = None):
    return verify_account(authorization, "KITCHEN")["id"]


def member_id(authorization: Annotated[str | None, Header()] = None):
    return verify_account(authorization, "MEMBER")["id"]


Guest = Annotated[int, Depends(guest_id)]
GuestIdentity = Annotated[dict, Depends(guest_identity)]
Staff = Annotated[int, Depends(staff_id)]
StaffAccount = Annotated[dict, Depends(staff_account)]
StaffManager = Annotated[int, Depends(staff_manager_id)]
Kitchen = Annotated[int, Depends(kitchen_id)]
Member = Annotated[int, Depends(member_id)]

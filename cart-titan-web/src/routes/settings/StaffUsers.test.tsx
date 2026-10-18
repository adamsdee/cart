import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { StaffAccessEditor, accessSummary, type Staff } from "./StaffUsers";
import type { AuthUser } from "../../shared/api/types";
import { canManageSettings, canFinanceLane } from "../../app/access";

afterEach(cleanup);
const actor: AuthUser = {id:"1",email:"tech@buybetter.ng",name:"Tech",role_codes:[],permissions:["staff.manage"]};
const staff: Staff = {id:2,email:"staff@buybetter.ng",full_name:"Staff",role_codes:["order_processor"],is_active:true,access_owner:false,access_manager:false,zoho_approved:true,access_version:3};
const roles = [{value:"order_processor",label:"Order Processor",description:"Process orders"},{value:"finance_lead",label:"Finance Lead",description:"Approve refunds"}];
const props = {actor,staff,roles,saving:false,onSave:vi.fn(),onClose:vi.fn()};
it("gives an access-only manager settings access without finance authority",()=>{expect(canManageSettings(actor)).toBe(true);expect(canFinanceLane(actor)).toBe(false);});
it("saves role changes with the viewed version and no protected fields",()=>{
  const onSave=vi.fn();render(<StaffAccessEditor {...props} onSave={onSave}/>);
  fireEvent.click(screen.getByLabelText(/Finance Lead/));fireEvent.click(screen.getByRole("button",{name:"Save access"}));
  expect(onSave).toHaveBeenCalledWith({version:3,role_codes:["order_processor","finance_lead"]});
  expect(screen.queryByLabelText("Access manager")).not.toBeInTheDocument();
});
it("blocks self-assignment and owner changes",()=>{
  const {rerender}=render(<StaffAccessEditor {...props} staff={{...staff,id:Number(actor.id)}}/>);
  expect(screen.getByRole("button",{name:"Save access"})).toBeDisabled();
  rerender(<StaffAccessEditor {...props} staff={{...staff,access_owner:true}}/>);
  expect(screen.getByRole("button",{name:"Save access"})).toBeDisabled();
});
it("only owner can toggle management authority and disable a manager",()=>{
  const {rerender}=render(<StaffAccessEditor {...props} staff={{...staff,access_manager:true}}/>);
  expect(screen.getByLabelText("Account active")).toBeDisabled();
  rerender(<StaffAccessEditor {...props} actor={{...actor,permissions:["staff.manage","staff.owner"]}} staff={{...staff,access_manager:true}}/>);
  expect(screen.getByLabelText("Account active")).not.toBeDisabled();
  expect(screen.getByLabelText("Access manager")).not.toBeDisabled();
});
it("keeps failed saves visible and prevents duplicate submissions",()=>{
  render(<StaffAccessEditor {...props} saving error="Access changed. Reload and try again."/>);
  expect(screen.getByRole("alert")).toHaveTextContent("Access changed");
  expect(screen.getByRole("button",{name:"Saving…"})).toBeDisabled();
});
it("explains revocation in plain English",()=>{
  expect(accessSummary({id:1,actor:"owner",created_at:"2026-10-18",action:"access_changed",before:{is_active:true,access_manager:true},after:{is_active:false,access_manager:false}})).toBe("Removed access management. Disabled account and ended its sessions");
});
